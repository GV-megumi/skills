
"""
邮件发送 MCP 服务端
使用 FastMCP 框架实现邮件发送功能，支持纯文本和HTML格式邮件

启动命令配置:
{
  "transport": "stdio", 
  "command": "python",
  "args": [
    "mcpstdio/mail.py"
  ],
  "env": {
    "SMTP_SERVER": "smtp.qq.com",
    "SMTP_PORT": "465", 
    "SENDER_EMAIL": "your_email@qq.com",
    "SENDER_PASSWORD": "your_app_password",
    "SENDER_NAME": "智能助理"
  }
}

功能:
- send_mail: 发送邮件，支持纯文本和HTML格式
- get_mail_config: 查看邮件服务配置信息

requirements:
fastmcp==2.6.0
pydantic==2.10.6
"""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
import traceback
import time
import os
import logging
from typing import List
from fastmcp import FastMCP
from pydantic import Field

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 从环境变量获取邮件配置
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.qq.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD", "")
SENDER_NAME = os.getenv("SENDER_NAME", "智能助理")


# 验证必需的配置
if not SENDER_EMAIL or not SENDER_PASSWORD:
    logger.error("SENDER_EMAIL and SENDER_PASSWORD environment variables are required")
    raise ValueError("Email configuration is incomplete")


# 创建 FastMCP 实例
mail_mcp = FastMCP("Mail Sender")

def send_email_internal(
    smtp_server: str, 
    smtp_port: int, 
    sender_email: str, 
    password: str, 
    recipient_emails: List[str], 
    cc_emails: List[str],
    subject: str, 
    body: str,
    body_format: str = "text"
) -> bool:
    """
    内部邮件发送函数，带重试逻辑
    """
    max_retries = 3
    retry_delay = 5  # 秒
    
    if not isinstance(recipient_emails, list):
        recipient_emails = [recipient_emails]

    for attempt in range(max_retries):
        try:
            # 创建邮件对象
            msg = MIMEMultipart()
            msg['From'] = formataddr((SENDER_NAME, sender_email))
            msg['To'] = ",".join(recipient_emails)
            
            # 添加抄送邮箱
            if cc_emails and isinstance(cc_emails, list) and len(cc_emails) > 0:
                msg['Cc'] = ",".join(cc_emails)
                # 将抄送邮箱添加到收件人列表中
                all_recipients = recipient_emails + cc_emails
            else:
                all_recipients = recipient_emails
            
            msg['Subject'] = subject
            msg['Date'] = formatdate(localtime=True)

            # 添加邮件正文，根据格式设置类型
            if body_format.lower() == "html":
                msg.attach(MIMEText(body, 'html', 'utf-8'))
            else:
                msg.attach(MIMEText(body, 'plain', 'utf-8'))

            server = None
            # 根据端口号选择不同的连接方式
            if smtp_port == 465:
                logger.info("正在通过 SSL 连接到 SMTP 服务器 %s:%s...", smtp_server, smtp_port)
                server = smtplib.SMTP_SSL(smtp_server, smtp_port)
            else:
                logger.info("正在连接到 SMTP 服务器 %s:%s...", smtp_server, smtp_port)
                server = smtplib.SMTP(smtp_server, smtp_port)
                logger.info("正在启动 TLS 加密...")
                server.starttls()

            logger.info("正在登录...")
            server.login(sender_email, password)
            logger.info("正在发送邮件...")
            server.sendmail(sender_email, all_recipients, msg.as_string())
            server.quit()
            
            # 显示发送结果
            logger.info("✓ 邮件已成功发送至收件人: %s", recipient_emails)
            if cc_emails and isinstance(cc_emails, list) and len(cc_emails) > 0:
                logger.info("✓ 抄送至: %s", cc_emails)
            return True  # 发送成功，直接返回
        
        except smtplib.SMTPException as e:
            logger.error("✗ 邮件发送失败 (第 %s 次尝试): %s", attempt + 1, e)
            if attempt < max_retries - 1:
                logger.info("将在 %s 秒后重试...", retry_delay)
                time.sleep(retry_delay)
            else:
                logger.error("已达到最大重试次数，发送失败。")
                traceback.print_exc()
                return False
        except Exception as e:
            logger.error("✗ 发送邮件时发生未知错误: %s", e)
            traceback.print_exc()
            return False
            
    return False  # 如果循环结束仍未成功


@mail_mcp.tool(description="邮件发送工具：使用SMTP发送邮件")
async def send_mail(
    subject: str = Field(description="邮件主题"),
    body: str = Field(description="邮件正文内容"),
    recipients: List[str] = Field(description="收件人邮箱列表，必须指定至少一个收件人"),
    body_format: str = Field(default="text", description="正文格式：'text'(纯文本) 或 'html'(HTML格式)"),
    cc_emails: List[str] = Field(default_factory=list, description="抄送邮箱列表，可选")
) -> str:
    """发送邮件"""
    try:
        if not recipients:
            return "Error: Please specify at least one recipient email address"
        
        # 验证正文格式参数
        if body_format.lower() not in ["text", "html"]:
            return "Error: Body format must be 'text' or 'html'"
        
        # 发送邮件
        success = send_email_internal(
            smtp_server=SMTP_SERVER,
            smtp_port=SMTP_PORT,
            sender_email=SENDER_EMAIL,
            password=SENDER_PASSWORD,
            recipient_emails=recipients,
            cc_emails=cc_emails,
            subject=subject,
            body=body,
            body_format=body_format
        )
        
        if success:
            return f"邮件发送成功，收件人: {', '.join(recipients)}"
        else:
            return "邮件发送失败"
            
    except Exception as e:
        logger.error(f"邮件发送异常: {e}")
        traceback.print_exc()
        return f"邮件发送异常: {e}"


@mail_mcp.tool(description="获取邮件服务配置信息")
async def get_mail_config() -> str:
    """获取当前邮件服务的配置信息"""
    config_info = f"""邮件服务配置信息:
- SMTP服务器: {SMTP_SERVER}
- SMTP端口: {SMTP_PORT}
- 发件人: {SENDER_EMAIL}
- 发件人名称: {SENDER_NAME}
"""
    return config_info





def test_mail_config():
    """测试邮件配置是否完整"""
    try:
        logger.info("测试邮件配置...")
        logger.info(f"SMTP服务器: {SMTP_SERVER}:{SMTP_PORT}")
        logger.info(f"发件人: {SENDER_EMAIL}")
        logger.info(f"发件人名称: {SENDER_NAME}")
        logger.info("邮件配置测试完成")
        return True
    except Exception as e:
        logger.error(f"邮件配置测试失败: {e}")
        import sys
        print(f"邮件配置测试失败: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    try:
        # 启动时测试邮件配置
        test_mail_config()
        
        # 使用stdio运行模式
        mail_mcp.run()
    except KeyboardInterrupt:
        logger.info("程序被用户中断")
        import sys
        sys.exit(0)
    except Exception as e:
        logger.error(f"邮件MCP服务启动失败: {e}")
        import sys
        print(f"邮件MCP服务启动失败: {e}", file=sys.stderr)
        sys.exit(1)
