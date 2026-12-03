/* SlideJudge — interfaz y flujo */
(function(){
  var $ = function(id){return document.getElementById(id);};
  var BASE="/demo";
  var STATE={refs:[],lista:[],configCargada:false};
  function esc(s){return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}
  function post(path,body,isForm){
    var opts=isForm?{method:"POST",body:body}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body||{})};
    return fetch(BASE+path,opts).then(function(r){return r.json().then(function(d){if(!r.ok)throw new Error(d.error||("HTTP "+r.status));return d;});});
  }

  document.addEventListener("mouseover",function(e){
    var t=e.target.closest(".help-q");if(!t)return;
    var b=t.getBoundingClientRect(),div=document.createElement("div");
    div.textContent=t.dataset.tip||"";
    div.style.cssText="position:fixed;z-index:99;background:#1e293b;color:#fff;padding:10px;border-radius:8px;font-size:12px;max-width:300px;";
    div.style.left=Math.min(window.innerWidth-310,Math.max(8,b.left))+"px";div.style.top=(b.bottom+6)+"px";
    document.body.appendChild(div);
  });
  document.addEventListener("mouseout",function(e){if(e.target.closest(".help-q")){var d=document.querySelector("div[style*='z-index: 99']");if(d)d.remove();}});

  fetch(BASE+"/datos").then(function(r){return r.json();}).then(function(d){
    var sel=$("modelo");sel.innerHTML="";
    d.modelos.forEach(function(m){var o=document.createElement("option");o.value=m.id;o.textContent=m.label+(m.recommended?" ★":"");sel.appendChild(o);});
    sel.value=d.default;
    STATE.configCargada=true;
  });

  function guardarConfig(){
    post("/config",{api_key:$("api-key").value.trim(),modelo:$("modelo").value}).then(function(){
      $("estado-key").textContent=$("api-key").value.trim()?"Clave guardada ✓":"Sin clave";
    });
  }
  function probar(){
    $("estado-key").textContent="Probando…";
    post("/probar",{api_key:$("api-key").value.trim(),modelo:$("modelo").value}).then(function(d){
      $("estado-key").textContent=d.ok?"✓ Conexión OK":"❌ "+(d.error||"Fallo");
    }).catch(function(e){$("estado-key").textContent="❌ "+e.message;});
  }
  function subirRubrica(input){
    var f=input.files[0];if(!f)return;
    var fd=new FormData();fd.append("file",f);
    post("/rubrica/archivo",fd,true).then(function(d){
      $("rubrica-texto").value=d.text;$("fuente-rubrica").textContent="Fuente: "+d.source;
    }).catch(function(e){$("fuente-rubrica").textContent="Error: "+e.message;});
  }
  function guardarRubrica(){
    post("/rubrica/guardar",{text:$("rubrica-texto").value,source:$("fuente-rubrica").textContent.replace("Fuente: ","")||"Manual"});
  }
  function anadirRef(input){
    var f=input.files[0];if(!f)return;
    var fd=new FormData();fd.append("file",f);
    $("estado-pres").textContent="Procesando referencia…";
    post("/referencia/anadir",fd,true).then(function(d){
      STATE.refs.push({id:String(STATE.refs.length+1),name:f.name,slides:d.slides});
      renderRefs();
      $("estado-pres").textContent="Referencia añadida: "+d.slides+" diapositivas.";
    }).catch(function(e){$("estado-pres").textContent="Error: "+e.message;});
  }
  function quitarRef(id){
    post("/referencia/quitar",{id:id}).then(function(){STATE.refs=STATE.refs.filter(function(r){return r.id!==id;});renderRefs();});
  }
  function renderRefs(){
    $("lista-refs").innerHTML=STATE.refs.map(function(r){
      return '<div style="display:flex;justify-content:space-between;align-items:center;padding:4px 0;border-bottom:1px solid #f3f4f6">'+
        '<span class="small">'+esc(r.name)+' ('+r.slides+')</span><button class="btn btn-sm" onclick="quitarRef(\''+r.id+'\')">✕</button></div>';
    }).join("")||'<p class="small">Sin presentaciones de referencia.</p>';
  }
  function subirPresentacion(input){
    var f=input.files[0];if(!f)return;
    if(!$("api-key").value.trim()){$("estado-pres").textContent="Primero introduce tu API key de Gemini.";return;}
    var fd=new FormData();fd.append("file",f);
    $("estado-pres").textContent="Extrayendo diapositivas…";
    guardarConfig();
    post("/presentacion/subir",fd,true).then(function(d){
      $("estado-pres").textContent=d.count+" diapositivas extraídas de "+d.fileName+".";
      STATE.lista=[];
      $("card-evaluar").style.display="block";
      $("resumen-config").innerHTML="<strong>Archivo:</strong> "+esc(d.fileName)+"<br><strong>Diapositivas:</strong> "+d.count+
        "<br><strong>Rúbrica:</strong> "+($("rubrica-texto").value.trim()?"activa":"no")+
        "<br><strong>Referencias:</strong> "+STATE.refs.length;
    }).catch(function(e){$("estado-pres").textContent="Error: "+e.message;});
  }
  function evaluar(){
    $("logs").textContent="Analizando…";
    post("/evaluar",{}).then(function(d){
      $("logs").textContent=(d.logs||[]).join("\n");
      $("panel-subir").style.display="none";
      $("panel-resultados").style.display="block";
      var r=d.result;
      $("valoracion-global").textContent="Valoración global: "+r.overallAssessment;
      $("resumen").textContent=r.summary;
      $("info-modelo").textContent="Evaluado con "+r.model;
      $("criterios").innerHTML=(r.criteria||[]).map(function(c){
        return '<div class="card" style="padding:10px;margin:6px 0"><strong>'+esc(c.name)+'</strong><p class="small">'+esc(c.feedback)+'</p></div>';
      }).join("");
      $("diapositivas").innerHTML=(r.slides||[]).map(function(s){
        return '<div class="card" style="padding:10px;margin:6px 0"><strong>'+s.slideNumber+'. '+esc(s.title)+'</strong>'+
          '<p class="small"><strong>Fortalezas:</strong> '+esc((s.strengths||[]).join("; "))+'</p>'+
          '<p class="small"><strong>Mejoras:</strong> '+esc((s.improvements||[]).join("; "))+'</p></div>';
      }).join("");
    }).catch(function(e){$("logs").textContent="Error: "+e.message;});
  }
  function reset(){post("/reset",{}).then(function(){location.reload();});}

  window.guardarConfig=guardarConfig;window.probar=probar;window.subirRubrica=subirRubrica;
  window.guardarRubrica=guardarRubrica;window.anadirRef=anadirRef;window.quitarRef=quitarRef;
  window.subirPresentacion=subirPresentacion;window.evaluar=evaluar;window.reset=reset;
  renderRefs();
})();
