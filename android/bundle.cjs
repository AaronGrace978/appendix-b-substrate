// Android WebView does not reliably route nested worker imports through WebViewClient.
// Package the worker as one local file, with no network-backed module loader.
const fs = require("node:fs");
const read = file => fs.readFileSync("node_modules/pyodide/" + file);
const out = "build/generated/worker";
fs.mkdirSync(out,{recursive:true});
for(const file of ["pyodide.asm.js","pyodide.asm.wasm","pyodide.js","pyodide-lock.json","python_stdlib.zip"]) {
  const old = out+"/"+file;
  if(fs.existsSync(old)) fs.unlinkSync(old);
}
const files = Object.fromEntries(["pyodide-lock.json","pyodide.asm.wasm","python_stdlib.zip"]
  .map(file=>[file,read(file).toString("base64")]));
fs.writeFileSync(out+"/runner.js",[
  read("pyodide.js"),read("pyodide.asm.js"),
  "const files = "+JSON.stringify(files)+";",
  fs.readFileSync("worker.js")
].join("\n;\n"));
