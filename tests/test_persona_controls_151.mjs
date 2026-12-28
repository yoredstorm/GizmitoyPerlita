import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
const moduleSource=readFileSync(new URL("../app/static/persona-controls.js",import.meta.url),"utf8");
const {describeTrait}=await import("data:text/javascript;base64,"+Buffer.from(moduleSource).toString("base64"));
const catalog=JSON.parse(execFileSync(process.env.PYTHON||"python",["-c","from app.persona import trait_catalog; import json; print(json.dumps(trait_catalog()))"],{encoding:"utf8",cwd:new URL("..",import.meta.url)}));

test("each slider displays the exact direction the backend supplies at every level",()=>{
  for(const [group,traits] of Object.entries(catalog.groups)){
    for(const [key,scale] of Object.entries(traits)){
      for(const [i,value] of [0,.2,.4,.6,.8].entries()){
        assert.deepEqual(describeTrait(catalog,group,key,value),{
          text:Math.round(value*100)+" % · "+scale.levels[i].label,
          direction:scale.levels[i].direction
        });
      }
    }
  }
});
test("Perlita's values are unmistakable",()=>{
  assert.equal(describeTrait(catalog,"interaction","patience",.05).text,"5 % · Muy impaciente");
  assert.equal(describeTrait(catalog,"interaction","fear_sensitivity",.1).text,"10 % · Difícil de asustar");
  assert.equal(describeTrait(catalog,"interaction","patience",1).text,"100 % · Muy paciente");
});
