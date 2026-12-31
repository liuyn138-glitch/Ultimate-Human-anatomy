// Self-contained review aid, built using the already reviewed viewer dependency lock.
import {readFileSync,writeFileSync} from "node:fs";
import {dirname,resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";

const root=dirname(fileURLToPath(import.meta.url));
const deps=resolve(process.env.HH_VIEWER_DEPS||join(root,"../../viewer/node_modules"));
const build=createRequire(import.meta.url)(join(deps,"esbuild")).build;
const [input,output]=process.argv.slice(2);
if(!input||!output)throw Error("Expected app-data.json and output.html");
const txt=p=>readFileSync(p,"utf8").replace(/\r\n?/g,"\n");
const src=p=>txt(join(root,p));
const lock=JSON.parse(src("../../viewer/package-lock.json"));
for(const name of ["three","esbuild"]){
  const version=JSON.parse(txt(join(deps,name,"package.json"))).version;
  if(lock.packages["node_modules/"+name].version!==version)throw Error("Recheck reviewed versions");
}
const raw=txt(input);
const batch=JSON.parse(raw);
const ports=JSON.parse(src("../../reports/codex/lumen/profiles.json")).ports_sha256;
if(ports!==batch.digest||Object.keys(batch.ports).length!==8)throw Error("Candidate mismatch");
const built=await build({
  absWorkingDir:root,entryPoints:["main.mjs"],nodePaths:[deps],bundle:true,format:"iife",target:"es2022",
  minify:true,charset:"utf8",write:false,legalComments:"inline",metafile:true,
});
if(Object.values(built.metafile.outputs).some(out=>out.imports.length))throw Error("External reference");
const license=txt(join(deps,"three/LICENSE")).trim();
const code="/*! Three.js "+lock.packages["node_modules/three"].version+"\n"+license+"\n*/\n"+
  "const DATA="+raw+";\n"+built.outputFiles[0].text;
const js=code.replace(/<\/script/gi,"<\\/script").replace(/<!--/g,"\\x3C!--");
const css=src("style.css");
const hash=s=>"sha256-"+createHash("sha256").update(s,"utf8").digest("base64");
const values={JS:js,CSS:css,JS_HASH:hash(js),CSS_HASH:hash(css)};
const html=src("index.html").replace(/\{\{([A-Z_]+)\}\}/g,(_,k)=>values[k]);
if(html.includes("undefined</style>")||/https?:\/\/[^\s"]+\.js["']/.test(html))throw Error("Build failure");
writeFileSync(output,html,{flag:"wx"});
console.log("Offline app",Buffer.byteLength(html),"bytes",hash(html));
