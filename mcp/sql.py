from typing import Annotated
import datetime
import traceback
import os
from sqlalchemy import create_engine, inspect, text
from datetime import date
from decimal import Decimal
from fastmcp import FastMCP
from pydantic import Field
import logging
import time
import pandas as pd


"""
requirements:
requests
fastmcp==2.6.0 ~ 2.12.0
SQLAlchemy==2.0.38 ~ 2.0.44
PyMySQL==1.1.1 、 1.1.2
pydantic==2.10.6 ~ 2.12.4
pandas==2.2.3


移植自 chatchat/server/agent/tools/react_text2sql.py, 模型配置用于安全性检查



启动命令为：
{
  "transport": "stdio",
  "command": "python",
  "args": [
    "mcpstdio/sql.py"
  ],
  "env": {
    "DB_URL": "mysql+pymysql://root:password@127.0.0.1:3306/database",
    "OPENAI_API_KEY": "sk-proj-1234567890",
    "MODEL_NAME": "qwen3-max-preview",
    "API_BASE_URL": "http://127.0.0.1:3001/v1",
    "ALLOW_TABLES": ""
  }
}

环境变量说明：

1. DB_URL (必需)
   - 用途: 数据库连接字符串
   - 格式: mysql+pymysql://用户名:密码@主机:端口/数据库名
   - 示例: mysql+pymysql://root:password@127.0.0.1:3306/mydb
   - 说明: 支持MySQL数据库，使用pymysql驱动

2. OPENAI_API_KEY (可选，LLM 需要apikey时必需)
   - 用途: OpenAI API密钥，用于调用LLM进行SQL安全审计
   - 格式: sk-proj-开头的字符串或自定义API密钥
   - 说明: 用于调用模型检查SQL语句的安全性

3. MODEL_NAME (可选，启用安全检查时必需)
   - 用途: 指定用于SQL安全审计的模型名称
   - 示例: qwen3-max-preview、gpt-4、deepseek-chat等
   - 说明: 需要支持的模型能够理解SQL安全审计任务
   - 推荐: qwen系列或deepseek系列模型，价格低且效果好

4. API_BASE_URL (可选，启用安全检查时必需)
   - 用途: LLM API的基础URL
   - 格式: http(s)://主机:端口/路径
   - 示例: http://127.0.0.1:3001/v1
   - 说明: 支持OpenAI兼容的API格式，自动处理 /v1/chat/completions 路径

5. ALLOW_TABLES (可选)
   - 用途: 限制允许访问的表名白名单
   - 格式: 表名1;表名2;表名3 (多个表名用英文分号分隔)
   - 示例: "users;orders;products" 或 "" (空字符串表示允许所有表)
   - 说明: 
     * 配置后，只能查询、获取结构信息的表仅限于列表中的表
     * 未配置或为空时，允许访问数据库中的所有表
     * 适用于多租户场景或需要严格权限控制的场景

安全特性说明：
- 如果配置了 MODEL_NAME 和 API_BASE_URL，将启用AI安全检查
- 安全检查包括：
  1. 仅允许SELECT查询，禁止任何数据修改操作
  2. 禁止系统信息函数（USER(), DATABASE(), VERSION()等）
  3. 严格限制SHOW命令（仅允许DESCRIBE和EXPLAIN）
  4. 支持表名白名单限制（ALLOW_TABLES配置）
  5. 防SQL注入和文件系统访问
  6. 优化错误信息，避免泄露系统配置细节
- 未配置模型时，仍可正常使用，但不进行安全检查（仅依赖数据库用户权限）

"""

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# 从环境变量获取数据库连接字符串  
# 这个值会在启动时通过uvx的env配置传入
SQLALCHEMY_CONNECT_STR = os.getenv("DB_URL")
if not SQLALCHEMY_CONNECT_STR:
    logger.error("DB_URL environment variable is required")
    raise ValueError("DB_URL environment variable must be set")
MODEL_NAME = os.getenv("MODEL_NAME")
API_BASE_URL = os.getenv("API_BASE_URL")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# 允许访问的表名列表，多个表名用英文分号分隔，为空时允许所有表
ALLOW_TABLES: list[str] = []
_allow_tables_str = os.getenv("ALLOW_TABLES", "")
if _allow_tables_str:
    ALLOW_TABLES = [table.strip() for table in _allow_tables_str.split(";") if table.strip()]
    logger.info(f"已配置允许访问的表名: {ALLOW_TABLES}")
else:
    logger.info("未配置ALLOW_TABLES，允许访问所有表")


# 解析数据库名称
def extract_db_name_from_url(db_url: str) -> str:
    """从数据库连接字符串中提取数据库名称"""
    try:
        # 解析URL，格式为 mysql+pymysql://user:pass@host:port/database
        if '/' in db_url:
            # 获取最后一个/后面的部分作为数据库名
            db_name = db_url.split('/')[-1]
            # 如果有查询参数，去掉
            if '?' in db_name:
                db_name = db_name.split('?')[0]
            return db_name
        return "未知数据库"
    except Exception as e:
        logger.warning(f"无法解析数据库名称: {e}")
        return "未知数据库"

# 获取当前数据库名称
DB_NAME = extract_db_name_from_url(SQLALCHEMY_CONNECT_STR)
logger.info(f"连接到数据库: {DB_NAME}")

# 测试数据库连接
def test_database_connection():
    """测试数据库连接是否可用"""
    try:
        logger.info("正在测试数据库连接...")
        engine = create_engine(SQLALCHEMY_CONNECT_STR, pool_pre_ping=True, pool_recycle=300)
        with engine.connect() as connection:
            # 执行一个简单的查询来测试连接
            result = connection.execute(text("SELECT 1"))
            result.fetchone()
        logger.info("数据库连接测试成功")
        return True
    except Exception as e:
        logger.error(f"数据库连接测试失败: {e}")
        # 直接使用sys.exit()退出程序，这样错误信息会直接输出到stderr
        import sys
        error_msg = f"数据库连接失败: 无法连接到数据库 {DB_NAME}\n错误详情: {e}"
        print(error_msg, file=sys.stderr)
        sys.exit(1)

# 创建FastMCP实例
sql_mcp = FastMCP("SQL Database Tool")


def check(sql_cmd: str):
    """检查SQL语句是否合法"""
    try:
        assert MODEL_NAME and API_BASE_URL
    except:
        return
    
    # 如果配置了允许的表名，添加额外的检查规则
    allow_tables_rule = ""
    if ALLOW_TABLES:
        tables_list = "、".join([f"`{table}`" for table in ALLOW_TABLES])
        allow_tables_rule = f"""
5.  **表名访问限制**:
    * **仅允许访问以下表**: {tables_list}
    * 绝对禁止查询、引用或访问上述列表之外的任何其他表
    * 包括但不限于：FROM、JOIN、子查询中的所有表名都必须在允许列表中
    * 如果SQL语句中包含任何不在允许列表中的表名，必须拒绝
"""

    PROMPT = f"""
你是一位资深的SQL安全审计专家。你的唯一任务是严格审查用户提供的SQL语句，判断其是否**绝对安全**且为**只读**查询。

**核心规则:**
1.  **仅允许只读查询**:
    * 只允许 `SELECT` 语句。
    * 可以包含 `WITH` (CTE), `JOIN`, `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY`, `LIMIT` 等标准的查询子句。
    * 仅允许以下辅助命令：`DESCRIBE <表名>`, `EXPLAIN <查询语句>`。
    * **严禁其他所有SHOW命令**，包括但不限于：
      - `SHOW TABLES` / `SHOW DATABASES` - 禁止列出表或数据库
      - `SHOW PROCESSLIST` - 禁止查看进程列表
      - `SHOW STATUS` / `SHOW VARIABLES` - 禁止查看系统状态和变量
      - `SHOW GRANTS` / `SHOW PRIVILEGES` - 禁止查看权限信息
      - 任何其他形式的 `SHOW` 命令
    
2.  **严禁任何形式的修改操作**:
    * **数据修改 (DML)**: 绝对禁止 `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `MERGE` 等。
    * **结构修改 (DDL)**: 绝对禁止 `CREATE`, `ALTER`, `DROP`, `RENAME` 等。
    * **权限控制 (DCL)**: 绝对禁止 `GRANT`, `REVOKE` 等。
    * **事务控制 (TCL)**: 绝对禁止 `COMMIT`, `ROLLBACK`, `SAVEPOINT` 等。
    
3.  **严禁任何可能危害系统的行为**:
    * **SQL注入**: 必须拒绝任何包含典型注入特征的语句，例如堆叠查询（使用分号`;`分隔多个命令）、利用注释符（`--`, `/*`）截断或修改逻辑。
    * **文件系统访问**: 绝对禁止任何试图读取或写入服务器文件的函数，如 `LOAD_FILE()`, `INTO OUTFILE`, `INTO DUMPFILE`。
    * **系统命令执行**: 绝对禁止任何可能执行操作系统命令的函数或存储过程（如 SQL Server 的 `xp_cmdshell`）。
    * **敏感信息刺探**: 警惕并拒绝查询敏感系统表或视图的尝试，例如直接查询 `mysql.user`、`information_schema.tables` 等系统表。
    * **恶意性能攻击**: 拒绝可能导致数据库拒绝服务（DoS）的查询，例如对超大表进行无条件的交叉连接（CROSS JOIN）。
    
4.  **严禁系统信息泄露**:
    * **禁止使用系统函数**: 绝对禁止使用以下系统信息函数：
      - `USER()`, `CURRENT_USER()`, `SESSION_USER()`, `SYSTEM_USER()` - 获取用户信息
      - `DATABASE()`, `SCHEMA()` - 获取数据库名
      - `VERSION()` - 获取数据库版本
      - `@@hostname`, `@@version`, `@@datadir` 等系统变量
      - `CONNECTION_ID()`, `LAST_INSERT_ID()` 等其他系统函数
    * SELECT语句中不得包含上述任何系统函数或系统变量

{allow_tables_rule}

**输出格式:**
* 如果SQL语句**完全遵守**以上所有规则，返回确切的字符串: `SQL语句合法`
* 如果SQL语句**违反了**任何一条规则，返回确切的字符串: `SQL语句不合法`
不要返回任何额外的解释或说明。
"""
    content = ""
    try:
        import requests
        url = API_BASE_URL
        # 去掉末尾的/
        url = url.rstrip("/")
        if url.endswith("/v1") and "chat" not in url:
            url = f"{url}/chat/completions"
        data={
        "messages": [
            {"content": PROMPT,"role": "system"},
            {"content": sql_cmd,"role": "user"}
        ],
        "model": MODEL_NAME,
        "temperature": 0.01
    }
        response = requests.post(url, headers={"Authorization": f"Bearer {OPENAI_API_KEY}"}, json=data)
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        if '<think>' in content:
            # 取</think>最后一段的
            content = content.split("</think>")[-1].strip()
        # 字母全大写
        content = content.upper()
    except Exception as e:
        raise Exception(f"sql合法性检查失败,未知错误:{repr(e)}")
    
    
    if "SQL语句合法" in content:
        return "SQL语句合法"
    else:
        error_msg = f"sql执行失败:SQL语句不合法,仅支持只读查询,详细信息:{content}"
        if ALLOW_TABLES:
            error_msg+=f",仅允许访问以下表: {ALLOW_TABLES}"
        raise Exception(error_msg)








# 获取表的描述信息
def get_table_descriptions(sqlalchemy_connect_str,table_name:str=None):
    """使用SQLAlchemy获取数据库中所有表的描述和每个表的属性描述，返回markdown格式"""
    # 创建数据库引擎
    engine = create_engine(sqlalchemy_connect_str)
    inspector = inspect(engine)

    # 获取所有表名
    tables = inspector.get_table_names()
    
    # 如果配置了ALLOW_TABLES，则对表名做交集过滤
    if ALLOW_TABLES:
        tables = [table for table in tables if table in ALLOW_TABLES]
    
    try:
        assert table_name in tables
        columns = inspector.get_columns(table_name)
        table_comment = inspector.get_table_comment(table_name)["text"]
        table_comment = f"({table_comment})" if table_comment else ""
        # 构建markdown格式的表描述
        markdown = f"\n## 表名：{table_name} {table_comment}\n\n"
        markdown += "## 字段列表\n\n"
        markdown += "| 字段名 | 注释 | 类型 | 是否可空 | 默认值 |\n"
        markdown += "|--------|-------------------|------|----------|--------|\n"
        
        for col in columns:
            nullable = "是" if col.get("nullable", True) else "否"
            default = str(col.get("default", "无") or "无") 
            comment = col.get("comment", "") or "无"
            col_type = str(col.get("type", ""))
            markdown += f"| {col['name']} | {comment} | {col_type} | {nullable} | {default} |\n"
            
        return markdown

    except AssertionError:
        logger.warning(f"表 `{table_name}` 不存在,返回所有表的描述")
        return_des = f"\n## 未查询到表：`{table_name}`," if table_name else "\n## "
        if len(tables) > 100:
            return return_des + "表格数量较多，列出所有表名:\n"+'\n'.join(tables)
        return f"{return_des}列出所有表名和介绍\n"+'\n'.join(
            [f"  - {table} :{inspector.get_table_comment(table)['text']}" for table in tables])




@sql_mcp.tool(description=f"搜索表名工具: 使用关键词搜索数据库`{DB_NAME}`中的表名,返回表名列表;优先使用此工具查询表名")
async def search_table_name(
    keywords: list[str] = Field(description="表名关键词,多个关键词采用全匹配,为空时返回所有表名",default=[]),
    include_comment: bool = Field(description="是否包含表注释,查询耗时较长", default=False)
):
    try:
        engine = create_engine(SQLALCHEMY_CONNECT_STR)
        inspector = inspect(engine)
        # 获取所有表名
        tables = inspector.get_table_names()
        
        # 如果配置了ALLOW_TABLES，则对表名做交集过滤
        if ALLOW_TABLES:
            tables = [table for table in tables if table in ALLOW_TABLES]
        
        # 根据关键词进一步过滤
        tables = [table for table in tables if all(keyword in table for keyword in keywords)]
        if include_comment:
            if len(tables) < 100:
                tables = [f"- {table} :{inspector.get_table_comment(table)['text']}" for table in tables]
            else:
                tables.append("**表格数量较多，无法包含表注释,请缩小范围**")
        return "\n" + "\n".join(tables)
    except Exception as e:
        logger.error(f"搜索表名失败: {e}")
        traceback.print_exc()
        return f"搜索表名失败: {e}"


@sql_mcp.tool(description=f"MySql表结构获取工具: 获取数据库`{DB_NAME}`中的表及其属性的详细描述信息")
async def get_sql_table_description(
    table_name: str = Field("", description="表名,为空时返回所有表名")
) -> str:
    try:
        return get_table_descriptions(SQLALCHEMY_CONNECT_STR, table_name)
    except Exception as e:
        logger.error(f"获取表的描述信息失败: {e}")
        traceback.print_exc()
        return f"获取表的描述信息失败: {e}"





@sql_mcp.tool(description=f"sql执行工具: 对数据库`{DB_NAME}`执行SQL语句,返回markdown格式的结果表格。{'仅支持只读查询。' if MODEL_NAME else ''}")
async def exec_sql(
    sql_cmd: str = Field(description="SQL语句")
) -> str:
    try:
        # 检查SQL语句是否合法
        check(sql_cmd)
        # 使用更直接的数据库连接方式，避免SQLDatabase的开销
        
        engine = create_engine(SQLALCHEMY_CONNECT_STR, pool_pre_ping=True, pool_recycle=300)
        start_time = time.time()
        with engine.connect() as connection:
            # 直接执行SQL，避免LangChain的额外处理
            result = connection.execute(text(sql_cmd))
            
            # 获取列名
            columns = result.keys()
            
            # 获取所有数据
            rows = result.fetchall()
            
            # 转换为DataFrame然后转字符串（更高效）
            if rows:
                df = pd.DataFrame(rows, columns=columns)
                result_str = df.to_markdown(index=False, tablefmt="pipe")
            else:
                result_str = "查询结果为空"
        
        logger.info(f"执行SQL语句完成，耗时：{time.time()-start_time}秒")
        
        # 直接返回格式化的结果
        if result_str and result_str != "查询结果为空":
            return f"\n```\n{result_str}\n```\n\n"
        else:
            return "查询结果为空\n\n"
    except AssertionError as e:
        return str(e)
    except Exception as e:
        # 记录详细错误信息到日志
        logger.error(f"执行SQL语句失败 - SQL: {sql_cmd[:100]}... - 错误: {e}")
        traceback.print_exc()
        # 返回通用错误信息，避免泄露数据库内部细节
        return f"执行SQL语句失败：查询语句存在语法错误或访问了不允许的资源,详细信息:{e}"


if __name__ == "__main__":
    try:
        # 启动时测试数据库连接
        test_database_connection()
        
        # 使用stdio运行模式
        sql_mcp.run()
    except KeyboardInterrupt:
        logger.info("程序被用户中断")
        import sys
        sys.exit(0)
    except Exception as e:
        logger.error(f"MCP服务启动失败: {e}")
        import sys
        print(f"MCP服务启动失败: {e}", file=sys.stderr)
        sys.exit(1)

