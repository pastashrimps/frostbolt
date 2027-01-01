"use strict";
// TypeScript is parsed as text only. Never load a project config, a plugin, an
// import, a user declaration file, or the project as a JavaScript module.
const fs=require("node:fs");
const path=require("node:path");
const ts=require(process.argv[2]);
const root=path.dirname(process.argv[2]);
const options={
  noEmit:true, types:[], strict:true, skipLibCheck:true, noResolve:true,
  target:ts.ScriptTarget.ES2020, module:ts.ModuleKind.ESNext, lib:["lib.es2020.d.ts"]
};
function check(input){
  const file="/candidate.ts";
  const unit=ts.createSourceFile(file,input.source,options.target,true,ts.ScriptKind.TS);
  const gap = message=>({gap:message});
  const defect = message=>({defect:message});
  if(unit.referencedFiles.length||unit.typeReferenceDirectives.length||unit.libReferenceDirectives.length||
     unit.hasNoDefaultLib||/@ts-(?:ignore|nocheck|expect-error)\b/i.test(input.source)||
     unit.statements.some(n=>ts.isImportDeclaration(n)||ts.isImportEqualsDeclaration(n)||
                             ts.isExportDeclaration(n)&&!!n.moduleSpecifier)){
    return gap("Project imports, compiler overrides and suppressed diagnostics need separate review.");
  }
  const libs=new Map();
  function read(name){
    if(name===file)return input.source;
    if(!/^\/lib\.[a-z0-9.-]+\.d\.ts$/.test(name))return undefined;
    if(!libs.has(name)){
      const lib=path.join(root,name.slice(1));
      if(!fs.existsSync(lib))return undefined;
      libs.set(name,fs.readFileSync(lib,"utf8"));
    }
    return libs.get(name);
  }
  const host={
    fileExists:n=>typeof read(n)==="string",readFile:read,
    getSourceFile:(n,ver)=>{
      if(n===file)return unit;
      const text=read(n);
      return typeof text==="string"?ts.createSourceFile(n,text,ver):undefined;
    },
    getDefaultLibFileName:()=>"/lib.es2020.d.ts",
    getDefaultLibLocation:()=>"/",getCurrentDirectory:()=>"/",
    getCanonicalFileName:s=>s, getDirectories:()=>[], useCaseSensitiveFileNames:()=>true,
    getNewLine:()=>"\n", writeFile:()=>{throw Error("Unexpected compiler write");}
  };
  const program=ts.createProgram([file],options,host);
  const errors=[...program.getSyntacticDiagnostics(unit),...program.getSemanticDiagnostics(unit)];
  if(program.getGlobalDiagnostics().length)return gap("The compiler could not establish a standalone type environment.");
  if(errors.length){
    const d=errors[0], loc=typeof d.start==="number"?unit.getLineAndCharacterOfPosition(d.start).line+1:0;
    const detail="Standalone TypeScript TS"+d.code+" at line "+loc+".";
    if([2304,2307,2318,2503,2552,2580,2583,2584,2591,2688,2792,7016].includes(d.code))
      return gap(detail+" An ambient dependency or definition might be missing.");
    return defect(detail+" "+ts.flattenDiagnosticMessageText(d.messageText," ").slice(0,180));
  }
  const checker=program.getTypeChecker();
  for(const spec of input.signatures){
    const fn=unit.statements.filter(n=>ts.isFunctionDeclaration(n)&&n.name?.text===spec.name&&n.body);
    if(fn.length!==1)return gap("Expected one named TypeScript function declaration for "+spec.name+".");
    const node=fn[0];
    if(node.typeParameters?.length||node.parameters.some(p=>p.dotDotDotToken||p.questionToken||p.initializer))
      return gap("Generic, rest and optional signatures need separate review.");
    const sig=checker.getSignatureFromDeclaration(node);
    if(!sig)return gap("The declared TypeScript signature could not be resolved.");
    const args=node.parameters.map(p=>checker.typeToString(checker.getTypeAtLocation(p)));
    const output=checker.getReturnTypeOfSignature(sig);
    const intrinsic={boolean:checker.getBooleanType(),number:checker.getNumberType(),string:checker.getStringType()};
    if(args.length!==spec.params.length||args.some((p,i)=>p!==spec.params[i])||
       !intrinsic[spec.result]||(output.flags & (ts.TypeFlags.Any|ts.TypeFlags.Never|ts.TypeFlags.Unknown))||
       !checker.isTypeAssignableTo(output,intrinsic[spec.result]))
      return defect("TypeScript signature disagrees with the requested parameter or result types for "+spec.name+".");
  }
  return {ok:true};
}
try{
  const input=JSON.parse(fs.readFileSync(0,"utf8"));
  const signatures=[{name:"twice",params:["number"],result:"number"}];
  const good=check({source:"export function twice(n:number):number { return n*2; }",signatures});
  const bad=check({source:'export function twice(n:number):number { return "bad"; }',signatures});
  const mismatch=check({source:"function twice(n:string):number { return 2; }",signatures});
  if(!good.ok||!bad.defect||!mismatch.defect)throw Error("Uncalibrated compiler");
  process.stdout.write(JSON.stringify(check(input)));
}catch{
  process.stdout.write(JSON.stringify({gap:"TypeScript compiler controls did not complete."}));
}
