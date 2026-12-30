"use strict";
// PDFs stay in this browser profile. Only user-selected files are stored.
const PDF_DB="growth-system-pdf-library";
let pdfDbPromise=null,pdfUrl=null,pdfSelected=null;
function openPdfDb(){
 if(!pdfDbPromise)pdfDbPromise=new Promise((resolve,reject)=>{
  const req=indexedDB.open(PDF_DB,1);
  req.onupgradeneeded=()=>req.result.createObjectStore("documents",{keyPath:"id",autoIncrement:true});
  req.onsuccess=()=>resolve(req.result);
  req.onerror=()=>{pdfDbPromise=null;reject(req.error)};
 });
 return pdfDbPromise;
}
async function pdfRecords(mode,operation){
 const db=await openPdfDb();
 return new Promise((resolve,reject)=>{
  const tx=db.transaction("documents",mode),req=operation(tx.objectStore("documents"));
  let result;req.onsuccess=()=>{result=req.result};
  tx.oncomplete=()=>resolve(result);
  tx.onerror=()=>reject(tx.error);
  tx.onabort=()=>reject(tx.error||Error("PDF library operation canceled."));
 });
}
function pdfPage(){
 return head("PDF Library","Read local documents alongside your manual study planner.")+
 '<section class="surface panel"><div class="pdf-toolbar"><div><h3>Local documents</h3><p class="sub">Files are stored in this browser profile on this PC.</p></div>'+
 '<label class="button primary pdf-add">＋ Add PDF<input id="pdfFile" type="file" accept=".pdf,application/pdf" hidden></label></div>'+
 '<div id="pdfList" class="pdf-list">Loading library…</div></section>'+
 '<section id="pdfReader" class="surface panel pdf-reader" hidden><div class="pdf-toolbar"><strong id="pdfName"></strong>'+
 '<div class="controls"><label>Page <input id="pdfPageNumber" type="number" min="1" value="1" aria-label="PDF page"></label>'+
 '<button id="pdfJump">Go</button><button id="pdfClose">Close reader</button></div></div>'+
 '<iframe id="pdfFrame" title="PDF document reader"></iframe>'+
 '<p class="sub">Use the built-in PDF controls to zoom, search, and browse pages.</p></section>';
}
async function initPdfPage(){
 const input=$("pdfFile");if(!input)return;
 input.onchange=async()=>{
  const file=input.files[0];if(!file)return;
  try{
   if(!file.name.toLowerCase().endsWith(".pdf"))throw Error("Choose a PDF file.");
   const signature=await file.slice(0,5).text();
   if(signature!=="%PDF-")throw Error("This file does not appear to be a PDF.");
   const id=await pdfRecords("readwrite",s=>s.add({name:file.name,size:file.size,blob:file.slice(0,file.size,"application/pdf"),page:1,added:new Date().toISOString()}));
   await refreshPdfList();await openPdf(id);notify("PDF added locally");
  }catch(e){notify(e.message||"Could not store the PDF. Check browser storage space.")}
  finally{input.value=""}
 };
 $("pdfJump").onclick=()=>jumpPdf();
 $("pdfClose").onclick=()=>closePdf();
 $("pdfPageNumber").onkeydown=e=>{if(e.key==="Enter")jumpPdf()};
 try{await refreshPdfList();if(pdfSelected)await openPdf(pdfSelected)}
 catch(e){if($("pdfList"))$("pdfList").textContent="Unable to open local PDF storage."}
}
async function refreshPdfList(){
 const records=await pdfRecords("readonly",s=>s.getAll());
 const list=$("pdfList");if(!list)return;
 list.innerHTML=records.length?records.map(r=>'<div class="row"><div><strong>'+esc(r.name)+'</strong><div class="sub">'+(r.size/1048576).toFixed(1)+' MB</div></div><div class="controls"><button data-pdf-open="'+r.id+'">Read</button><button data-pdf-delete="'+r.id+'">Remove</button></div></div>').join(""):empty("No PDFs yet. Add a document to start reading.");
}
async function openPdf(id){
 const doc=await pdfRecords("readonly",s=>s.get(Number(id)));
 if(!doc||!$("pdfReader"))return;
 if(pdfUrl)URL.revokeObjectURL(pdfUrl);
 pdfSelected=Number(id);pdfUrl=URL.createObjectURL(doc.blob);
 $("pdfName").textContent=doc.name;$("pdfPageNumber").value=doc.page||1;
 $("pdfFrame").src=pdfUrl+"#page="+(doc.page||1);
 $("pdfReader").hidden=false;
}
function closePdf(){
 if($("pdfFrame"))$("pdfFrame").removeAttribute("src");
 if(pdfUrl)URL.revokeObjectURL(pdfUrl);
 pdfUrl=null;pdfSelected=null;
 if($("pdfReader"))$("pdfReader").hidden=true;
}
async function jumpPdf(){
 const pageNo=Math.max(1,Math.floor(Number($("pdfPageNumber").value)||1));
 if(!pdfUrl||!pdfSelected)return;
 $("pdfFrame").src=pdfUrl+"#page="+pageNo;
 try{
  const doc=await pdfRecords("readonly",s=>s.get(pdfSelected));
  if(doc){doc.page=pageNo;await pdfRecords("readwrite",s=>s.put(doc))}
 }catch(e){notify("Could not save the page bookmark.")}
}
document.addEventListener("click",async e=>{
 const b=e.target.closest("[data-pdf-open],[data-pdf-delete]");if(!b)return;
 try{
  if(b.dataset.pdfOpen)await openPdf(b.dataset.pdfOpen);
  else if(confirm("Remove this PDF from the app library? Your original file will remain untouched.")){
   const id=Number(b.dataset.pdfDelete);
   if(pdfSelected===id)closePdf();
   await pdfRecords("readwrite",s=>s.delete(id));await refreshPdfList();notify("Removed from library");
  }
 }catch(err){notify(err.message)}
});
