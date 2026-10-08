#!/usr/bin/env node
// Parse prepared catalogs with an explicitly identified installed formatter.
// This writes only an optional report; it never edits app resources or config.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

function argumentsOf(argv) {
  const options={};
  const valued=new Set(['resources','catalog','messages','compare-to','output','formatter','factory-export','english']);
  for(let i=0;i<argv.length;i++) {
    const name=argv[i];
    if(name==='--allow-missing') {options['allow-missing']=true;continue;}
    if(!name.startsWith('--')||!valued.has(name.slice(2))||!argv[i+1]||argv[i+1].startsWith('--')) throw new Error(`Unknown or missing argument: ${name}`);
    options[name.slice(2)]=argv[++i];
  }
  for(const required of ['resources','catalog','messages']) if(!options[required]) throw new Error(`Missing --${required}`);
  return options;
}

function readJson(file) {
  const text=fs.readFileSync(file,'utf8').replace(/^\uFEFF/,'');
  const data=JSON.parse(text);
  if(!data||Array.isArray(data)||typeof data!=='object') throw new Error(`Catalog is not a JSON object: ${file}`);
  // Catalogs are flat dictionaries. Scan JSON strings without mistaking escaped
  // quotes/braces in message values for keys; JSON.parse alone hides duplicates.
  const keys=new Set();let depth=0,expectKey=false;
  for(let i=0;i<text.length;i++) {
    const char=text[i];
    if(char==='"') {
      const start=i++;
      for(;i<text.length;i++) {if(text[i]==='\\') {i++;continue;}if(text[i]==='"') break;}
      if(depth===1&&expectKey) {
        const key=JSON.parse(text.slice(start,i+1));
        if(keys.has(key)) throw new Error(`Duplicate JSON key ${key}: ${file}`);
        keys.add(key);expectKey=false;
      }
    } else if(char==='{'||char==='[') {depth++;if(depth===1&&char==='{') expectKey=true;}
    else if(char==='}'||char===']') depth--;
    else if(char===','&&depth===1) expectKey=true;
  }
  return data;
}

function canonical(value) {
  if(Array.isArray(value)) return value.map(canonical);
  if(value&&typeof value==='object') return Object.fromEntries(Object.keys(value).filter(k=>k!=='location').sort().map(k=>[k,canonical(value[k])]));
  return value;
}

function signature(nodes) {
  const result=[];
  for(const node of nodes) {
    if(node.type===0) continue;
    const item={type:node.type,value:node.value??null};
    if(node.style!==undefined) item.style=canonical(node.style);
    if(node.type===6) {item.offset=node.offset;item.pluralType=node.pluralType;}
    // Keep each tag/selector's own subtree. A flat scope string would lose
    // ownership when sibling tags share a name and could miss moved arguments.
    if(node.children) item.children=signature(node.children);
    if(node.options) item.options=Object.fromEntries(Object.keys(node.options).sort().map(key=>[key,signature(node.options[key].value)]));
    result.push(JSON.stringify(item));
  }
  return result.sort();
}

async function main() {
  const options=argumentsOf(process.argv.slice(2));
  const resources=path.resolve(options.resources);
  const directories={desktop:'',frontend:'ion-dist/i18n',dynamic:'ion-dist/i18n/dynamic',statsig:'ion-dist/i18n/statsig'};
  if(!(options.catalog in directories)) throw new Error('Unknown catalog');
  const englishFile=options.english||path.join(resources,directories[options.catalog],'en-US.json');
  const english=readJson(englishFile),translated=readJson(options.messages);
  const previous=options['compare-to']?readJson(options['compare-to']):null;
  if(options.output) {
    let directory=path.resolve(options.output);const suffix=[];
    while(!fs.existsSync(directory)) {suffix.unshift(path.basename(directory));const parent=path.dirname(directory);if(parent===directory) break;directory=parent;}
    const resolved=path.join(fs.realpathSync(directory),...suffix);
    const relative=path.relative(fs.realpathSync(resources),resolved);
    if(relative===''||(!relative.startsWith('..'+path.sep)&&relative!=='..'&&!path.isAbsolute(relative))) throw new Error('Write reports outside inspected resources');
  }
  let formatter=options.formatter;
  if(!formatter) {
    const assets=path.join(resources,'ion-dist/assets/v1');
    const files=fs.readdirSync(assets).filter(name=>/^vendor-intl-.*\.js$/.test(name));
    if(files.length!==1) throw new Error('Formatter is not uniquely identified; use --formatter after inspecting this version');
    formatter=path.join(assets,files[0]);
  }
  const module=await import(pathToFileURL(path.resolve(formatter)).href);
  const exportName=options['factory-export']||'u';
  if(typeof module[exportName]!=='function') throw new Error(`Formatter factory export ${exportName} changed; inspect current bundle`);
  const intl=module[exportName]({locale:'zh-CN',messages:{},onError:error=>{throw error;}});
  if(typeof intl?.formatters?.getMessageFormat!=='function') throw new Error('Export does not provide expected message formatter');
  const missing=Object.keys(english).filter(key=>!(key in translated));
  const removed=previous?Object.keys(previous).filter(key=>!(key in translated)):[];
  const changed=Object.keys(translated).filter(key=>!previous||previous[key]!==translated[key]);
  const failures=[];let parsedCount=0,structureCompared=0;
  for(const[key,value]of Object.entries(translated)) {
    if(typeof value!=='string') {failures.push({key,kind:'non-string'});continue;}
    let after;
    try {after=intl.formatters.getMessageFormat(value,'zh-CN').getAst();parsedCount++;}
    catch(error) {failures.push({key,kind:'parse',error:error.message});continue;}
    if(previous&&previous[key]===value||!(key in english)) continue;
    try {
      const before=intl.formatters.getMessageFormat(english[key],'en-US').getAst();structureCompared++;
      if(JSON.stringify(signature(before))!==JSON.stringify(signature(after))) failures.push({key,kind:'structure'});
    } catch(error) {failures.push({key,kind:'english-baseline',error:error.message});}
  }
  const report={read_only:true,catalog:options.catalog,formatter:path.resolve(formatter),factory_export:exportName,english_keys:Object.keys(english).length,translated_keys:Object.keys(translated).length,changed_keys:changed.length,parsed_count:parsedCount,structure_compared:structureCompared,missing_keys:missing,removed_previous_keys:removed,failures};
  report.passed=failures.length===0&&removed.length===0&&(options['allow-missing']||missing.length===0);
  const output=JSON.stringify(report,null,2);
  if(options.output) {fs.mkdirSync(path.dirname(path.resolve(options.output)),{recursive:true});fs.writeFileSync(options.output,output+'\n');}
  console.log(output);
  if(!report.passed) process.exitCode=1;
}

main().catch(error=>{console.error(error.message);process.exitCode=1;});
