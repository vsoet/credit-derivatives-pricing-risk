'use strict';
importScripts('engine.js');
self.onmessage=({data:m})=>{
  try{self.postMessage({...m,g:RiskEngine.pmf(m.pd,m.rho),t:RiskEngine.pmf(m.pd,m.rho,m.df)});}
  catch(e){self.postMessage({id:m.id,key:m.key,error:e.message});}
};
