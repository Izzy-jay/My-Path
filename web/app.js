"use strict";
const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const nav=[["Workspace",[["Dashboard","◈"],["Priorities","◎"],["Calendar","▦"]]],["Learning",[["Study Planner","▤"],["Campaign Roadmap","⚑"],["Daily Checklist","✓"],["PDF Library","▧"]]],["Outcomes",[["Portfolio","▣"],["Deep Work & Risks","◷"],["Stopping","⊘"],["Blueprint","◇"],["90-Day Test","◫"]]],["System",[["Settings / Export","⚙"]]]];
let calendarWeek=false;
let data=null,page="Dashboard",metric="Shipped",range=28,frequency="Daily",selectedDay="",lastLoadedToday="",trackId=null,submitAction=null,toastTimer;
const iso=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
const shift=(d,n)=>{let x=new Date(d+"T12:00:00");x.setDate(x.getDate()+n);return iso(x)};
const weekStartIndex=()=>{let s=Object.fromEntries((data?.settings||[]).map(x=>[x.key,x.value]));return Math.min(6,Math.max(0,Number(s.week_start??0)))};
const weekStartFor=d=>shift(d,-((new Date(d+"T12:00:00").getDay()+6-weekStartIndex()+7)%7));
const fmt=d=>new Date(d+"T12:00:00").toLocaleDateString(undefined,{month:"short",day:"numeric"});
const sum=a=>a.reduce((x,y)=>x+y,0);
function notify(s){$("toast").textContent=s;$("toast").classList.add("show");clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").classList.remove("show"),2400)}
async function load(){const r=await fetch("/api/state",{headers:{"X-Growth-Token":window.GROWTH_API_TOKEN}});if(!r.ok)throw Error("Unable to load workspace");data=await r.json();data.token=window.GROWTH_API_TOKEN;if(!selectedDay||lastLoadedToday&&selectedDay===lastLoadedToday&&data.today!==lastLoadedToday)selectedDay=data.today;lastLoadedToday=data.today;render();if(!data.onboarding_complete&&!window.onboardingOpen){window.onboardingOpen=true;setTimeout(()=>showOnboarding(1),150)}}
async function save(action,values){const r=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json","X-Growth-Token":data.token},body:JSON.stringify({action,values})});const result=await r.json();if(!r.ok)throw Error(result.error||"Could not save");await load();if(action==='mission_complete'&&result.result?.badge)notify('+'+result.result.xp+' XP · Badge unlocked: '+result.result.badge+(result.result.reward_note?' · Reward: '+result.result.reward_note:''));else if(action==='mission_complete'&&result.result?.xp)notify('+'+result.result.xp+' study XP · Practice with proof earns completion rewards');else if(action==='mission_complete')notify('Mission complete · practice with proof earns XP');else notify("Saved locally")}
function navigate(name){page=name;render();document.querySelector("main").scrollTo(0,0)}
function button(label,fn,cls=""){return '<button class="'+cls+'" data-call="'+esc(fn)+'">'+esc(label)+'</button>'}
function head(title,sub,actions=""){return '<div class="page-head"><div><h1>'+esc(title)+'</h1><p class="sub">'+esc(sub)+'</p></div><div class="controls">'+actions+'</div></div>'}
function empty(s){return '<div class="empty">'+esc(s)+'</div>'}
function panel(title,body){return '<section class="surface panel"><h3>'+esc(title)+'</h3>'+body+'</section>'}
function table(cols,rows){return rows.length?'<div class="table-wrap"><table><thead><tr>'+cols.map(c=>'<th>'+esc(c[1])+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+cols.map(c=>'<td>'+esc(r[c[0]])+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>':empty("No entries yet.")}
function series(kind,days,end=data.today){let a=Array(days).fill(0),start=shift(end,1-days);let records=kind==="Shipped"?data.shipped:data.deep_work.filter(r=>r.type==="Production / Building");for(const r of records){if(r.date<start||r.date>end)continue;let i=Math.round((Date.parse(r.date)-Date.parse(start))/86400000);if(i>=0&&i<days)a[i]+=kind==="Shipped"?1:r.minutes/60}return a.map((v,i)=>({date:shift(start,i),v}))}
function spark(values,color){const max=Math.max(1,...values),n=values.length;let p=values.map((v,i)=>[2+96*i/Math.max(1,n-1),29-24*v/max]);let line=p.map(x=>x.join(",")).join(" ");return '<svg class="spark" viewBox="0 0 100 34" preserveAspectRatio="none" aria-hidden="true"><polygon points="2,33 '+line+' 98,33" fill="'+color+'" opacity=".12"/><polyline points="'+line+'" fill="none" stroke="'+color+'" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>'}
function streak(){let weeks=new Set(data.shipped.map(r=>weekStartFor(r.date)));let m=weekStartFor(data.today),n=0;if(!weeks.has(m))m=shift(m,-7);while(weeks.has(m)){n++;m=shift(m,-7)}return n}
function dashboard(){
 const shipped=series("Shipped",28),work=series("Production",28),prior=shift(data.today,-28);
 const oldShip=sum(series("Shipped",28,prior).map(x=>x.v)),oldWork=sum(series("Production",28,prior).map(x=>x.v));
 const active=data.goals.filter(g=>g.status==="Active"&&g.type==="Execution / Build").length;
 const sv=sum(shipped.map(x=>x.v)),wv=sum(work.map(x=>x.v));
 const weekStart=weekStartFor(data.today);
 const weeklyShips=data.shipped.filter(x=>x.date>=weekStart&&x.date<=data.today).length;
 const weeklyHours=sum(data.deep_work.filter(x=>x.type==="Production / Building"&&x.date>=weekStart&&x.date<=data.today).map(x=>x.minutes))/60;
 const cards=[
 ["Active priorities",active+" / 2","Capacity","#3B82F6",[Math.min(active,2),2],"Priorities"],
 ["Shipped",weeklyShips+" / "+data.shipped.length,"This week / total","#3B82F6",shipped.map(x=>x.v),"Shipped"],
 ["Production",weeklyHours.toFixed(1)+" h","This week · "+(sum(data.deep_work.filter(x=>x.type==="Production / Building").map(x=>x.minutes))/60).toFixed(1)+" h total","#2563EB",work.map(x=>x.v),"Production"],
 ["Ship streak",streak()+" wk","Consecutive weeks","#60A5FA",[0,0,0,streak()],"Portfolio"],
 ["Days since ship",data.diagnostic.days??"—","Last shipped artifact","#60A5FA",[0],"Portfolio"],
 ["Trap risk",data.diagnostic.score+" / 100",data.diagnostic.label,"#EF4444",[0,data.diagnostic.score],"Risk"]];
 return head("Dashboard","Your execution overview")+'<div class="section-head"><h2>Performance</h2><span class="pill">Last 28 days</span></div>'+
 '<div class="metrics">'+cards.map(([name,value,caption,color,values,action])=>'<button class="metric '+(metric===action?'selected':'')+'" data-metric="'+esc(action)+'"><div class="name">'+esc(name)+'</div><div class="value">'+esc(value)+'</div><div class="caption">'+esc(caption)+'</div>'+(name==='Trap risk'?'<progress max="100" value="'+data.diagnostic.score+'"></progress>':spark(values,color))+'</button>').join("")+'</div>'+
 '<section class="surface chart-panel"><div class="chart-controls"><div class="legend"><i></i><b>'+esc(metric)+'</b><span id="chartTotal" class="muted"></span></div><div class="controls">'+
 '<select id="range" aria-label="Date range">'+[7,28,84,365].map((v,i)=>'<option value="'+v+'" '+(v===range?'selected':'')+'>'+["1W","4W","12W","1Y"][i]+'</option>').join("")+'</select>'+
 '<select id="frequency" aria-label="Frequency">'+["Daily","Weekly"].map(v=>'<option '+(v===frequency?'selected':'')+'>'+v+'</option>').join("")+'</select></div></div><div class="plot" id="plot"></div></section>'+
 '<div class="action-row">'+button("＋ New priority","goal","primary")+button("Log ship","ship")+button("Log production","work")+button("Open 90-Day Test","go:90-Day Test")+'<button data-export="backup">Backup JSON</button><button data-export="proof">Export proof</button></div>'+
 '<div class="columns">'+panel("In focus",list(data.goals.filter(g=>g.status==="Active"&&g.type==="Execution / Build").slice(0,2),g=>g.title,g=>g.deliverable,"No active priorities yet."))+
 panel("Recent outcomes",list([...data.shipped].reverse().slice(0,3),g=>g.title,g=>g.value,"No shipped artifacts yet."))+'</div>';
}
function list(items,title,sub,none){return items.length?items.map(x=>'<div class="row"><div><strong>'+esc(title(x))+'</strong><div class="sub">'+esc(sub(x))+'</div></div></div>').join(""):empty(none)}
function drawChart(){
 const plot=$("plot");if(!plot)return;
 let points=series(metric,range);
 if(frequency==="Weekly"){let grouped=[];for(let i=0;i<points.length;i+=7)grouped.push({date:points[i].date,v:sum(points.slice(i,i+7).map(x=>x.v))});points=grouped}
 const total=sum(points.map(x=>x.v));$("chartTotal").textContent=" · "+(metric==="Shipped"?total+" artifacts":total.toFixed(1)+" hours");
 const max=Math.max(4,Math.ceil(Math.max(...points.map(x=>x.v))/4)*4),L=48,R=980,T=18,B=240;
 const p=points.map((x,i)=>[L+(R-L)*i/Math.max(1,points.length-1),B-(B-T)*x.v/max]);
 const path=p.map(([x,y],i)=>(i?"L":"M")+x.toFixed(2)+" "+y.toFixed(2)).join(" ");
 let grid="";for(let i=0;i<=4;i++){let y=B-(B-T)*i/4;grid+='<line x1="'+L+'" x2="'+R+'" y1="'+y+'" y2="'+y+'" stroke="#94A3B8" stroke-opacity=".13"/><text x="38" y="'+(y+4)+'" text-anchor="end">'+(max*i/4).toFixed(max%4?1:0)+'</text>'}
 let labels="";for(let i of [...new Set([0,Math.floor((points.length-1)/3),Math.floor(2*(points.length-1)/3),points.length-1])])labels+='<text x="'+p[i][0]+'" y="268" text-anchor="'+(i===0?"start":i===points.length-1?"end":"middle")+'">'+esc(fmt(points[i].date))+'</text>';
 const has=total>0;
 plot.innerHTML='<svg viewBox="0 0 1000 280" preserveAspectRatio="none" role="img" aria-label="'+esc(metric+' chart')+'"><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3B82F6" stop-opacity=".34"/><stop offset="1" stop-color="#3B82F6" stop-opacity=".025"/></linearGradient></defs><g fill="#94A3B8" font-size="12" font-family="Segoe UI, sans-serif">'+grid+labels+'</g>'+
 (has?'<path d="'+path+' L'+R+' '+B+' L'+L+' '+B+' Z" fill="url(#area)"/><path class="chart-line" d="'+path+'" fill="none" stroke="#3B82F6" stroke-width="2.5" vector-effect="non-scaling-stroke"/>':'')+
 '<g id="cross" visibility="hidden"><line id="crossline" y1="'+T+'" y2="'+B+'" stroke="#94A3B8" stroke-dasharray="4 4"/><circle id="crossdot" r="4.5" fill="#60A5FA" stroke="#fff"/></g></svg>'+
 (has?'':'<div class="empty-plot">No activity in this range</div>')+'<div class="tip"></div>';
 const svg=plot.querySelector("svg"),cross=$("cross"),line=$("crossline"),dot=$("crossdot"),tip=plot.querySelector(".tip");
 svg.addEventListener("pointermove",e=>{let rect=svg.getBoundingClientRect(),x=(e.clientX-rect.left)/rect.width*1000;let i=Math.max(0,Math.min(points.length-1,Math.round((x-L)/(R-L)*(points.length-1))));let [px,py]=p[i];cross.setAttribute("visibility","visible");line.setAttribute("x1",px);line.setAttribute("x2",px);dot.setAttribute("cx",px);dot.setAttribute("cy",py);tip.textContent=fmt(points[i].date)+" · "+points[i].v.toFixed(metric==="Shipped"?0:1)+(metric==="Shipped"?" shipped":" h");tip.style.display="block";tip.style.left=Math.max(0,Math.min(rect.width-145,e.clientX-rect.left+10))+"px";tip.style.top=Math.max(0,(py/280*rect.height)-38)+"px"});
 svg.addEventListener("pointerleave",()=>{cross.setAttribute("visibility","hidden");tip.style.display="none"});
}


const cols=(...pairs)=>pairs;
function goalPage(){return head("Priorities","Keep execution focused on two active goals.",button("＋ New priority","goal","primary"))+
 table(cols(["title","Goal"],["type","Type"],["status","Status"],["progress","Progress"],["deliverable","Deliverable"]),data.goals)+
 '<div class="action-row">'+data.goals.map(g=>'<button class="small-btn" data-op="goal_detail" data-id="'+g.id+'">'+esc(g.title)+'</button>').join("")+'</div>'}
function portfolioPage(){return head("Shipped Portfolio","Evidence of completed work.",button("＋ Log ship","ship","primary")+'<button data-export="proof">Export Markdown</button>')+
 panel("Weekly ship gate",'<div class="calendar-grid">'+Array.from({length:12},(_,i)=>{let d=shift(data.today,-((new Date(data.today+"T12:00:00").getDay()+6)%7)-7*(11-i));let pass=data.shipped.some(s=>s.date>=d&&s.date<shift(d,7));return '<div class="day surface '+(pass?'good':'muted')+'">'+fmt(d)+'<div>'+ (pass?'PASS':'—')+'</div></div>'}).join("")+'</div>')+
 '<div class="section-head"><h2>Artifacts</h2></div>'+table(cols(["title","Title"],["deliverable","Deliverable"],["problem","Problem"],["value","Value"],["proof","Proof"],["date","Date"]),data.shipped)+"<div class=\"action-row\">"+data.shipped.map(x=>"<button data-ship-proof=\""+x.id+"\">Review Proof with AI · "+esc(x.title)+"</button>").join("")+"</div>"}
function deepPage(){return head("Deep Work & Risks","Track production blocks and calculated risks.",button("Start timer","timer","primary")+button("Log block","work")+button("Log risk","risk"))+
 panel("Work blocks",table(cols(["date","Date"],["minutes","Minutes"],["type","Type"],["note","Output"]),data.deep_work))+
 panel("Calculated risks",table(cols(["date","Date"],["action","Action"],["level","Level"],["outcome","Lesson"]),data.risks))+
 '<div class="action-row">'+button("Log avoided excuse","excuse")+'</div>'}
function stoppingPage(){return head("Deliberately Stopping","Review paused and dropped work.",button("＋ Add stop","stop","primary"))+
 panel("Stopping list",table(cols(["item","Item"],["date","Date"]),data.stop_list))+
 panel("Paused goals",list(data.goals.filter(g=>["Dropped","Postponed"].includes(g.status)),g=>g.title,g=>g.reason||g.status,"No stopped goals."))+
 data.goals.filter(g=>["Dropped","Postponed"].includes(g.status)).map(g=>'<button data-op="activate" data-id="'+g.id+'">Reactivate '+esc(g.title)+'</button>').join("")}
function blueprintPage(){return head("5-Year Blueprint","Your priorities and outcomes by year.")+'<div class="columns">'+data.tiers.map((t,i)=>panel(t,list(data.goals.filter(g=>g.tier===i+1&&g.status==="Active"),g=>g.title,g=>g.deliverable,"No active goals.")+'<p class="sub">'+data.shipped.filter(s=>s.tier===i+1).length+' shipped</p>')).join("")+'</div>'}
function calendarPage(){
 let d=new Date(selectedDay+"T12:00:00"),first=iso(new Date(d.getFullYear(),d.getMonth(),1));
 let offset=(new Date(first+"T12:00:00").getDay()+6-weekStartIndex()+7)%7;
 const weekStart=weekStartFor(selectedDay);
 const chaptersOn=day=>data.study_missions.filter(m=>m.date===day&&!data.daily_missions.some(dm=>dm.chapter_id===m.chapter_id)).map(m=>({...m,c:data.study_chapters.find(c=>c.id===m.chapter_id)})).filter(m=>m.c);
 const count=day=>data.calendar_tasks.filter(x=>x.date===day).length+chaptersOn(day).length+data.daily_missions.filter(x=>x.date===day).length;
 let cells=Array.from({length:offset},()=>'<div></div>');
 for(let i=0;i<new Date(d.getFullYear(),d.getMonth()+1,0).getDate();i++){
  let day=shift(first,i),n=count(day);
  cells.push('<button class="day '+(day===selectedDay?'selected':'')+'" data-day="'+day+'">'+(i+1)+'<div class="sub">'+(n?n+' tasks':'')+'</div></button>');
 }
 const days=calendarWeek?Array.from({length:7},(_,i)=>shift(weekStart,i)):[selectedDay];
 const items=day=>data.daily_missions.filter(m=>m.date===day).map(m=>'<div class="row"><div>'+esc(m.title)+'<div class="sub">Campaign mission · '+esc(m.mission_type)+' · '+m.xp_reward+' XP</div></div><span class="pill">'+esc(m.status)+'</span></div>').join("")+data.calendar_tasks.filter(x=>x.date===day).map(x=>
 '<div class="row"><div>'+esc(x.title)+'<div class="sub">'+esc(x.notes)+'</div></div><div class="controls">'+
 '<button data-op="calendar_toggle" data-id="'+x.id+'">'+(x.done?'Undo':'Done')+'</button>'+
 '<button data-op="calendar_move" data-id="'+x.id+'">Edit</button></div></div>').join("")+
 chaptersOn(day).map(m=>'<div class="row"><div>'+esc(m.c.title)+'<div class="sub">Study chapter</div></div>'+
 '<button data-op="calendar_chapter" data-id="'+m.chapter_id+'">Reschedule</button></div>').join("");
 return head("Calendar",d.toLocaleDateString(undefined,{month:"long",year:"numeric"}),button("＋ Action","calendar","primary"))+
 '<div class="action-row">'+button("← Month","prevMonth")+button("Today","today")+button("Month →","nextMonth")+
 button(calendarWeek?"Day view":"Week view","calendarView")+'</div>'+
 (calendarWeek?'':'<div class="calendar-grid">'+cells.join("")+'</div>')+
 days.map(day=>'<div class="section-head"><h2>'+fmt(day)+'</h2></div>'+(items(day)||empty("No tasks scheduled."))).join("");
}
function studyPage(){let tracks=data.study_tracks;if(!tracks.some(t=>t.id===trackId))trackId=tracks[0]?.id??null;
 let chapters=data.study_chapters.filter(c=>c.track_id===trackId);
 return head("Study Planner","Enter and organize your own study tracks.",button("＋ Track","track","primary")+button("Import PDF TOC","pdfImport")+button("Ollama settings","ollamaSettings"))+
 '<section class="surface panel"><div class="row"><strong>Local Ollama</strong><span id="ollamaIndicator" class="pill">Checking…</span><span id="ollamaHint" class="sub"></span></div></section>'+studyAskPanel()+
 '<div class="controls"><select id="trackSelect" aria-label="Track">'+(tracks.length?'':'<option value="">No tracks yet</option>')+tracks.map(t=>'<option value="'+t.id+'" '+(t.id===trackId?'selected':'')+'>'+esc(t.title)+(t.active?'':' · paused')+'</option>').join("")+'</select>'+
 (trackId?button("＋ Chapter","chapter")+button("Create project","project")+'<button data-op="track_plan" data-id="'+trackId+'">What To Do for Track</button><button data-op="track_edit" data-id="'+trackId+'">Track safety details</button><button data-op="track_toggle" data-id="'+trackId+'">Toggle active</button><button data-export="track" data-id="'+trackId+'">Export proof</button>':'')+'</div>'+
 (chapters.length>=3&&chapters.slice(-3).every(c=>data.study_missions.some(m=>m.chapter_id===c.id&&m.study_done&&!m.practice_done))?'<p class="warn">Preparation Trap: complete a practice task.</p>':'')+
 '<div class="section-head"><h2>Chapters</h2></div>'+studyChapterTable(chapters)+
 '<div class="action-row">'+chapters.map(c=>'<button data-op="chapter_edit" data-id="'+c.id+'">'+esc(c.title)+'</button>').join("")+'</div>'+
 panel("Projects",list(data.study_projects.filter(p=>p.track_id===trackId),p=>p.title,p=>p.deliverable,"No projects yet."))}
function checklistPage(){let recall=data.recall_items.filter(r=>r.active&&r.due_date<=selectedDay);let campaign=data.daily_missions.filter(m=>m.date===selectedDay&&m.status!=='Completed'&&data.study_tracks.some(t=>t.id===m.track_id&&t.active));let missions=data.study_missions.filter(m=>m.date===selectedDay&&!data.daily_missions.some(dm=>dm.chapter_id===m.chapter_id)).map(m=>({...m,c:data.study_chapters.find(c=>c.id===m.chapter_id)})).filter(m=>m.c&&m.c.status==="Open"&&data.study_tracks.some(t=>t.id===m.c.track_id&&t.active));
 return head("Daily Checklist",fmt(selectedDay),button("← Day","prevDay")+button("Today","today")+button("Day →","nextDay"))+
 (recall.length?panel("Today's 30-second recall",recall.map(r=>'<div class="recall-item"><strong>'+esc(r.question)+'</strong><textarea id="recallAnswer'+r.id+'" placeholder="Write a short answer"></textarea>'+(r.answer?'<details><summary>Compare with saved answer</summary><p class="sub">'+esc(r.answer)+'</p></details>':'')+'<button data-recall="'+r.id+'">Review answer</button></div>').join('')):'')+
 campaign.map(m=>panel(m.title,'<p class="sub">'+esc(m.mission_type)+' · '+esc(m.difficulty)+' · '+m.xp_reward+' XP</p><p>'+esc(m.description)+'</p><div class="action-row"><button data-focus="'+m.id+'">Start Focus</button><button data-review-proof="'+m.id+'">Review Proof with AI</button><button data-campaign-complete="'+m.id+'">Finish & Add Proof</button></div>')).join('')+(missions.map(m=>panel(m.c.title,'<p class="sub">Pages '+esc(m.c.pages)+'</p>'+ 
 '<div class="row"><label><input type="checkbox" data-check="study_done" data-id="'+m.chapter_id+'" '+(m.study_done?'checked':'')+'> Study · '+esc(m.c.study)+'</label></div>'+
 '<div class="row"><label><input type="checkbox" data-check="practice_done" data-id="'+m.chapter_id+'" '+(m.practice_done?'checked':'')+'> Practice · '+esc(m.c.practice)+'</label></div>'+
 '<div class="action-row"><button data-op="proof" data-id="'+m.chapter_id+'">Proof / notes</button><button data-op="chapter_proof_review" data-id="'+m.chapter_id+'">Review Proof with AI</button><button data-op="complete" data-id="'+m.chapter_id+'">Complete</button><button data-op="move_chapter" data-id="'+m.chapter_id+'">Reschedule</button></div>')).join("")||empty("No open missions for this date."))}
function recoveryBanner(){let limit=shift(data.today,-2),n=data.daily_missions.filter(m=>m.status!=="Completed"&&m.date<=limit).length;if(!n)return "";return panel("Plan recovery","You are behind by "+n+" missions. Rebalance upcoming plan? <div class=\"action-row\"><button data-recovery=\"14\">Reschedule across next 14 days</button><button data-recovery=\"casual\">Lower pace to Casual</button><button data-recovery=\"steady\">Lower pace to Steady</button><button data-recovery=\"keep\">Keep as is</button></div>")}function campaignPage(){let saved=Object.fromEntries(data.settings.map(x=>[x.key,x.value]));let defaultDays=JSON.parse(saved.onboarding_days||'[0,1,2,3,4]');let defaultMinutes=saved.onboarding_minutes||'45';let defaultPace=saved.onboarding_pace||'Steady';return head('Campaign Roadmap','Generate and adjust a study plan with daily missions, levels, and XP.')+recoveryBanner()+panel('Tracks',data.study_tracks.map(t=>'<div class="row"><strong>'+esc(t.title)+' · '+esc(t.campaign_status)+'</strong><div class="controls"><button data-campaign-status="Active" data-id="'+t.id+'">Activate</button><button data-campaign-status="Paused" data-id="'+t.id+'">Pause</button><button data-campaign-status="Queued" data-id="'+t.id+'">Queue</button><button data-campaign-status="Completed" data-id="'+t.id+'">Archive</button><button class="danger" data-campaign-delete="'+t.id+'">Delete</button></div></div>').join('')||empty('Import a PDF first.'))+panel('Plan controls','<form id="campaignForm"><label>Start date <input name="start_date" type="date" value="'+data.today+'"></label> <div class="campaign-days"><strong>Study days</strong>'+['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d,i)=>'<label><input type="checkbox" name="study_day" value="'+i+'" '+(defaultDays.includes(i)?'checked':'')+'>'+d+'</label>').join('')+'</div> <label>Max/day <select name="max_per_day"><option>1</option><option selected>2</option></select></label> <label>Time <select name="minutes"><option '+(defaultMinutes==='30'?'selected':'')+'>30</option><option '+(defaultMinutes==='45'?'selected':'')+'>45</option><option '+(defaultMinutes==='60'?'selected':'')+'>60</option><option '+(defaultMinutes==='90'?'selected':'')+'>90</option></select></label> <label>Difficulty <select name="difficulty"><option '+(defaultPace==='Casual'?'selected':'')+'>Casual</option><option '+(defaultPace==='Steady'?'selected':'')+'>Steady</option><option '+(defaultPace==='Hardcore'?'selected':'')+'>Hardcore</option></select></label> <label>Mode <select name="mode"><option value="interleave">Interleave</option><option value="sequential">Sequential</option><option value="focus">Focus current</option></select></label> <button class="primary" type="submit">Generate / Adjust Plan</button><button type="button" id="shiftPlan">Shift Remaining Plan</button></form>')+panel('Player','<div class="row"><strong>'+esc(data.player_stats[0]?.title||'Novice')+' · '+(data.player_stats[0]?.total_xp||0)+' XP</strong><span class="sub">'+(data.player_stats[0]?.streak||0)+' day streak</span></div><progress max="3000" value="'+Math.min(3000,data.player_stats[0]?.total_xp||0)+'"></progress>')+panel('Upcoming missions',data.daily_missions.filter(m=>m.date>=data.today).map(m=>'<div class="row"><div><strong>'+esc(m.date)+' · '+esc(m.title)+'</strong><div class="sub">'+esc(m.mission_type)+' · '+esc(m.difficulty)+' · '+m.xp_reward+' XP</div><div class="sub">'+esc(m.description)+'</div></div></div>').join('')||empty('Generate a plan to distribute missions.'))+panel('Levels',data.levels.map(l=>{let done=data.daily_missions.filter(m=>m.level_id===l.id&&m.status==='Completed').length;return '<div class="row"><div><strong>'+esc(l.title)+'</strong><div class="sub">'+done+'/'+l.required_missions+' missions · '+esc(l.status)+' · Reward: '+esc(l.reward_note||'not set')+'</div><progress max="'+Math.max(1,l.required_missions)+'" value="'+done+'"></progress></div><button data-level-reward="'+l.id+'">Set reward note</button></div>'}).join('')||empty('Levels appear after plan generation.'))+panel('Recent rewards',table(cols(['created','Date'],['badge','Badge'],['xp','XP'],['reward_note','Real-world reward']),data.rewards_log.slice(-10).reverse()))}
function reviewPage(){return head("90-Day Ultimate Test","Review what you finished and learned.",button("＋ New snapshot","review","primary"))+
 panel("Snapshot history",table(cols(["date","Date"],["first","What I finished"]),data.reviews.map(r=>({...r,first:JSON.parse(r.answers)[0]}))))+
 data.reviews.map(r=>panel(r.date,data.questions.map((q,i)=>'<div class="row"><div><strong>'+esc(q)+'</strong><p class="sub">'+esc(JSON.parse(r.answers)[i])+'</p></div></div>').join(""))).join("")}
function settingsPage(){let s=Object.fromEntries(data.settings.map(x=>[x.key,x.value]));return head('Settings / Export','Local preferences, backups, and reusable study plans.')+panel('Accessibility and reminders','<div class="settings-grid"><label>Font size<select id="prefFont"><option value="1" '+(s.font_scale==='1'?'selected':'')+'>Default</option><option value="1.1" '+(s.font_scale==='1.1'?'selected':'')+'>Large</option><option value="1.2" '+(s.font_scale==='1.2'?'selected':'')+'>Larger</option></select></label><label><input id="prefContrast" type="checkbox" '+(s.high_contrast==='1'?'checked':'')+'> High contrast</label><label><input id="prefReminder" type="checkbox" '+(s.reminders_enabled==='1'?'checked':'')+'> Daily reminder</label><label>Reminder time<input id="prefTime" type="time" value="'+esc(s.reminder_time||'09:00')+'"></label><label><input id="prefGrace" type="checkbox" '+(s.grace_day==='1'?'checked':'')+'> Rest / grace day</label><label>Week starts<select id="prefWeekStart">'+['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((d,i)=>'<option value="'+i+'" '+(String(s.week_start??'0')===String(i)?'selected':'')+'>'+d+'</option>').join('')+'</select></label><label>Auto-backup folder<input id="prefBackupFolder" value="'+esc(s.auto_backup_folder||'')+'" placeholder="Optional local folder"></label><button id="savePrefs" class="primary">Save preferences</button></div>')+panel('Local AI','<div class="action-row"><button data-call="ollamaSettings">Ollama model settings</button><button id="restartWizard">Run onboarding again</button></div>')+panel('Data and templates','<div class="action-row"><button data-export="backup">Backup JSON</button><button data-export="backup_zip">Backup ZIP</button><button id="restoreZip">Restore ZIP</button><button data-export="portfolio">Export portfolio Markdown</button><button data-export="portfolio_html">Export portfolio HTML</button><button data-export="weekly">Weekly ship report</button><button id="templateExport">Export selected track template</button><button id="templateImport">Import track template JSON</button></div>')+panel('Quick Capture inbox','<form id="captureForm"><textarea name="content" placeholder="Save a note or question for later"></textarea><button class="primary" type="submit">Save capture</button></form>'+data.inbox.filter(x=>x.status==='Open').map(x=>'<div class="row"><div>'+esc(x.content)+'<div class="sub">'+esc(x.kind)+' · '+esc(x.created)+'</div></div><div class="controls"><button data-inbox-convert="'+x.id+'" data-kind="Calendar task">Convert to task</button><button data-inbox-convert="'+x.id+'" data-kind="Project milestone">Project milestone</button><button data-inbox-ask="'+x.id+'">Ask AI</button></div></div>').join(''))}
function render(){if(!data)return;$("crumb").textContent=page;
 $("navigation").innerHTML=nav.map(([group,items])=>'<div class="nav-group">'+esc(group)+'</div>'+items.map(([name,icon])=>'<button class="nav-btn '+(page===name?'active':'')+'" data-nav="'+esc(name)+'"><span class="ico">'+icon+'</span>'+esc(name)+'</button>').join("")).join("");
 const views={"Dashboard":dashboard,"Priorities":goalPage,"Calendar":calendarPage,"Study Planner":studyPage,"Campaign Roadmap":campaignPage,"Daily Checklist":checklistPage,"PDF Library":pdfPage,"Portfolio":portfolioPage,"Deep Work & Risks":deepPage,"Stopping":stoppingPage,"Blueprint":blueprintPage,"90-Day Test":reviewPage,
 "Settings / Export":settingsPage};
 $("content").innerHTML=views[page]();if(page==="Dashboard")drawChart();
 const player=data.player_stats[0]||{title:'Novice',total_xp:0};if($('playerBadge'))$('playerBadge').textContent=player.title+' · '+player.total_xp+' XP';const prefs=Object.fromEntries(data.settings.map(x=>[x.key,x.value]));document.documentElement.style.fontSize=(prefs.font_scale||'1')+'em';document.body.classList.toggle('high-contrast',prefs.high_contrast==='1');
 if($('museSlot')){$('museSlot').textContent='Muse · '+(prefs.ollama_model||'llama3');$('museSlot').title='Primary local Ollama model; select to edit';$('museSlot').onclick=()=>openOllamaSettings()}
 if($('qwenSlot')){$('qwenSlot').textContent='Qwen · '+(prefs.ollama_fallback_model||'qwen2.5-coder:3b');$('qwenSlot').title='Fallback local Ollama model; select to edit';$('qwenSlot').onclick=()=>openOllamaSettings()}
 if(page==="PDF Library")initPdfPage();
 if($("trackSelect"))$("trackSelect").onchange=e=>{trackId=+e.target.value;render()};
 if(page==="Study Planner")initStudyControls();
 if($("range"))$("range").onchange=e=>{range=+e.target.value;drawChart()};
 if($("frequency"))$("frequency").onchange=e=>{frequency=e.target.value;drawChart()};
 if($('campaignForm'))$('campaignForm').onsubmit=async e=>{e.preventDefault();let f=Object.fromEntries(new FormData(e.target));f.study_days=[...e.target.querySelectorAll('[name=study_day]:checked')].map(x=>+x.value);try{showCampaignPreview(await campaignAction('plan_preview',f))}catch(err){notify(err.message)}};
 if($('shiftPlan'))$('shiftPlan').onclick=()=>$('campaignForm').requestSubmit();
 for(const b of document.querySelectorAll('[data-campaign-status]'))b.onclick=async()=>{try{await save('track_status',{id:+b.dataset.id,status:b.dataset.campaignStatus});if(['Active','Paused','Completed'].includes(b.dataset.campaignStatus))await previewCurrentPlan()}catch(e){if(b.dataset.campaignStatus==='Active'&&confirm('Two campaigns are already active. Queue this campaign instead? You can pause an active campaign first to activate it.'))try{await save('track_status',{id:+b.dataset.id,status:'Queued'})}catch(x){notify(x.message)}else notify(e.message)}};
 for(const b of document.querySelectorAll('[data-campaign-delete]'))b.onclick=async()=>{if(confirm('Delete this campaign and its extracted chapter text?'))try{await save('track_delete',{id:+b.dataset.campaignDelete});await previewCurrentPlan()}catch(e){notify(e.message)}};
 for(const b of document.querySelectorAll('[data-campaign-complete]'))b.onclick=()=>{let m=data.daily_missions.find(x=>x.id===+b.dataset.campaignComplete);modal('Complete campaign mission',[field('proof','Proof note or path','textarea')],'mission_complete',{id:m.id,study_done:true,practice_done:m.mission_type!=='Study'})};
 if($('savePrefs'))$('savePrefs').onclick=async()=>{try{if($('prefReminder').checked&&'Notification'in window&&Notification.permission==='default')try{await Notification.requestPermission()}catch(_){}await save('settings_save',{font_scale:$('prefFont').value,high_contrast:$('prefContrast').checked?'1':'0',reminders_enabled:$('prefReminder').checked?'1':'0',reminder_time:$('prefTime').value,grace_day:$('prefGrace').checked?'1':'0',auto_backup_folder:$('prefBackupFolder').value,week_start:$('prefWeekStart').value})}catch(e){notify(e.message)}};
 if($('restartWizard'))$('restartWizard').onclick=async()=>{await campaignAction('onboarding_reset',{});window.onboardingOpen=true;showOnboarding(1)};
 if($('captureForm'))$('captureForm').onsubmit=async e=>{e.preventDefault();try{await save('inbox_add',{content:new FormData(e.target).get('content'),kind:'Note'})}catch(x){notify(x.message)}};
 if($('templateExport'))$('templateExport').onclick=async()=>{let tid=trackId||data.study_tracks[0]?.id;if(!tid)return notify('Import a track first.');try{await studyJob('export',{export:'template',id:tid});notify('Track template saved with a native file dialog.')}catch(e){notify(e.message)}};
 if($('templateImport'))$('templateImport').onclick=async()=>{try{let r=await studyJob('native_template',{});if(!r)return;await campaignAction('track_template_import',r);await load();notify('Track template imported as a queued campaign')}catch(e){notify('Template import failed: '+e.message)}};
 if($('restoreZip'))$('restoreZip').onclick=async()=>{if(!confirm('Choose a My Path ZIP backup to restore. Current data will be backed up first.'))return;try{let path=await studyJob('restore_select',{});if(!path)return;await campaignAction('restore_zip',{path});await load();notify('Backup restored')}catch(e){notify('Restore failed: '+e.message)}};
 for(const b of document.querySelectorAll('[data-ship-proof]'))b.onclick=()=>openShipProof(+b.dataset.shipProof);
 for(const b of document.querySelectorAll('[data-export]'))b.onclick=async()=>{try{await studyJob('export',{export:b.dataset.export,id:b.dataset.id});notify('Export saved with a native file dialog.')}catch(e){notify(e.message)}};
 for(const b of document.querySelectorAll('[data-inbox-convert]'))b.onclick=async()=>{try{await save('inbox_convert',{id:+b.dataset.inboxConvert,kind:b.dataset.kind||'Calendar task',track_id:trackId||data.study_tracks[0]?.id})}catch(e){notify(e.message)}};
 for(const b of document.querySelectorAll('[data-inbox-ask]'))b.onclick=()=>{let item=data.inbox.find(x=>x.id===+b.dataset.inboxAsk);navigate('Study Planner');setTimeout(()=>{let q=document.getElementById('askQuestion');if(q)q.value=item.content},100)};
 for(const b of document.querySelectorAll('[data-recall]'))b.onclick=async()=>{let id=+b.dataset.recall;try{await save('recall_review',{id,answer:$('recallAnswer'+id).value})}catch(e){notify(e.message)}};
 for(const b of document.querySelectorAll('[data-focus]'))b.onclick=()=>startFocus(+b.dataset.focus);
 for(const b of document.querySelectorAll('[data-review-proof]'))b.onclick=()=>openCampaignProof(+b.dataset.reviewProof);
 for(const b of document.querySelectorAll('[data-level-reward]'))b.onclick=async()=>{let note=prompt('Optional real-world reward for completing this level:');if(note!==null)try{await save('level_reward',{id:+b.dataset.levelReward,note})}catch(e){notify(e.message)}};
 for(const b of document.querySelectorAll('[data-recovery]'))b.onclick=async()=>{if(b.dataset.recovery==='keep')return;let f={start_date:data.today,study_days:b.dataset.recovery==='14'?[0,1,2,3,4,5,6]:[0,1,2,3,4],max_per_day:2,minutes:45,difficulty:['casual','steady'].includes(b.dataset.recovery)?(b.dataset.recovery==='casual'?'Casual':'Steady'):'Steady',mode:'interleave'};try{showCampaignPreview(await campaignAction('plan_preview',f))}catch(e){notify(e.message)}};

}
async function campaignAction(action,values){const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Growth-Token':data.token},body:JSON.stringify({action,values})});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j.result}
async function previewCurrentPlan(){let plan=data.study_plan.filter(x=>x.active).sort((a,b)=>b.id-a.id)[0],settings=Object.fromEntries(data.settings.map(x=>[x.key,x.value]));let options={start_date:data.today,study_days:plan?JSON.parse(plan.study_days):JSON.parse(settings.onboarding_days||'[0,1,2,3,4]'),max_per_day:plan?.max_per_day||2,minutes:plan?.minutes||+(settings.onboarding_minutes||45),difficulty:plan?.difficulty||settings.onboarding_pace||'Steady',mode:plan?.mode||'interleave'};let preview=await campaignAction('plan_preview',options);if(preview.new||preview.moved)showCampaignPreview(preview)}
function generateRecallFor(chapterId){let c=data.study_chapters.find(x=>x.id===chapterId);if(!c)return;studyJob('recall_questions',{chapter_id:chapterId,title:c.title}).then(r=>{if(r.questions?.length)return campaignAction('recall_replace',{chapter_id:chapterId,questions:r.questions}).then(load)}).catch(()=>{})}
function showCampaignPreview(p){if($('dialog').open)$('dialog').close();let lines=p.days.slice(0,14).map(d=>'<div class="row"><strong>'+esc(d.date)+'</strong><div>'+d.missions.map(m=>'<div class="sub">'+esc(m.title)+' · '+esc(m.mission_type)+'</div>').join('')+'</div></div>').join('');$('dialogTitle').textContent='Plan Adjustment Preview';$('fields').innerHTML='<p>'+p.kept+' completed/history missions kept · '+p.moved+' future missions replaced · '+p.new+' missions scheduled across '+p.days_affected+' days · '+(p.overload_resolved?p.overload_resolved+' overloads resolved':'daily cap enforced')+'.</p><div style="max-height:50vh;overflow:auto">'+lines+'</div>';$('formError').textContent='';$('dialog').showModal();submitAction=async()=>{await save('plan_apply',p.options);$('dialog').close()}}
let onboardingPrefs={role:'Student',study_days:[0,1,2,3,4],minutes:45,pace:'Steady'};
function showOnboarding(step){$("dialogForm").querySelector('button[type="submit"]').hidden=true;$('dialogTitle').textContent='Welcome · Setup '+step+' of 3';$('formError').textContent='';submitAction=null;
 if(step===1){$('fields').innerHTML='<p class="sub">Choose a starting routine. You can change it later.</p><div class="field"><label>Learning profile</label><select id="wizRole"><option>Student</option><option>Career Switcher</option><option>Self-Taught Builder</option><option>Other</option></select></div><div class="field"><label>Study days (Mon–Sun)</label><div class="wizard-days">'+['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((x,i)=>'<label><input type="checkbox" value="'+i+'" '+(i<5?'checked':'')+'>'+x+'</label>').join('')+'</div></div><div class="field"><label>Daily time</label><select id="wizMinutes"><option>30</option><option selected>45</option><option>60</option><option>90</option></select></div><div class="field"><label>Pace</label><select id="wizPace"><option>Casual</option><option selected>Steady</option><option>Hardcore</option></select></div><button id="wizNext" class="primary" type="button">Continue</button>';$('wizNext').onclick=()=>{onboardingPrefs.role=$('wizRole').value;onboardingPrefs.study_days=[...document.querySelectorAll('.wizard-days input:checked')].map(x=>+x.value);onboardingPrefs.minutes=+$('wizMinutes').value;onboardingPrefs.pace=$('wizPace').value;if(!onboardingPrefs.study_days.length){$('formError').textContent='Choose at least one study day.';return}showOnboarding(2)};
 }else if(step===2){$('fields').innerHTML='<p class="sub">Ollama is optional. Your study planner works offline.</p><div id="wizardOllama" class="pill">Connection not checked</div><p id="wizardHint" class="sub">If offline: start Ollama with <code>ollama serve</code>, then pull a model such as <code>ollama pull qwen3:4b</code>.</p><div class="action-row"><button id="wizTest">Test local Ollama</button><button id="wizOffline">Continue</button></div>';$('wizTest').onclick=async()=>{let box=$('wizardOllama');box.textContent='Checking…';try{let x=await studyJob('models',{});let names=(x.models||[]).map(m=>m.name);box.textContent=names.length?'Connected · '+names.join(', '):'Connected · no models installed';$('wizardHint').textContent=names.length?'Local model detected.':'Run ollama pull qwen3:4b to install a local model.'}catch(e){box.textContent='Offline';$('wizardHint').textContent='Start the local service with ollama serve, then install a model with ollama pull qwen3:4b.'}};$('wizOffline').onclick=()=>showOnboarding(3);
 }else{$('fields').innerHTML='<p class="sub">Import a PDF or create a track, then generate a plan from Campaign Roadmap.</p><div class="action-row"><button id="wizPdf" class="primary">Import first PDF</button><button id="wizManual">Create manual track</button><button id="wizPreview">Preview initial plan</button><button id="wizDone">Finish setup</button></div><p class="sub">Your plan preview lets you check daily load before scheduling.</p>';$('wizPdf').onclick=async()=>{await campaignAction('onboarding_save',onboardingPrefs);window.onboardingOpen=false;$('dialog').close();navigate('Study Planner');setTimeout(()=>openPdfImport(),50)};$('wizManual').onclick=async()=>{await campaignAction('onboarding_save',onboardingPrefs);window.onboardingOpen=false;$('dialog').close();navigate('Study Planner');setTimeout(()=>openAction('track'),50)};$('wizPreview').onclick=async()=>{await campaignAction('onboarding_save',onboardingPrefs);try{showCampaignPreview(await campaignAction('plan_preview',{start_date:data.today,study_days:onboardingPrefs.study_days,max_per_day:2,minutes:onboardingPrefs.minutes,difficulty:onboardingPrefs.pace,mode:'interleave'}))}catch(e){$('formError').textContent=e.message}};$('wizDone').onclick=async()=>{await campaignAction('onboarding_save',onboardingPrefs);window.onboardingOpen=false;$('dialog').close();navigate('Campaign Roadmap')}}
 $('fields').querySelectorAll('button').forEach(b=>b.type='button');$('dialog').showModal();}
 $("dialog").addEventListener("close",()=>{$("dialogForm").querySelector('button[type="submit"]').hidden=false;});
function field(name,label,type="text",value="",options=[]){return {name,label,type,value,options}}
function openShipProof(id){let x=data.shipped.find(y=>y.id===id);modal('Portfolio proof review',[field('proof','Proof link or note','textarea',x.proof||'')],'ship_proof_edit',{id});appendProofReviewButton(x.title,0,x.proof)}
function openCampaignProof(id){let m=data.daily_missions.find(x=>x.id===id),c=data.study_chapters.find(x=>x.id===m?.chapter_id);if(!m)return;modal('Practice proof · '+m.title,[field('proof','Proof note or path','textarea',m.proof||'')],'mission_complete',{id:m.id,study_done:true,practice_done:m.mission_type!=='Study'});let b=document.createElement('button');b.type='button';b.className='small-btn';b.textContent='Review Proof with AI';$('fields').appendChild(b);let out=document.createElement('p');out.className='sub';$('fields').appendChild(out);b.onclick=async()=>{b.disabled=true;b.textContent='Reviewing…';try{let r=await studyJob('proof_review',{chapter_id:c?.id,title:c?.title||m.title,proof:$('dialogForm').elements.proof.value});out.textContent=(r.offline?'Offline guide · ':'AI review · ')+r.text;if(r.warning)notify('Ollama offline; showing a local review guide.')}catch(e){notify('Proof review failed: '+e.message)}finally{b.disabled=false;b.textContent='Review Proof with AI'}}}
function startFocus(id){let m=data.daily_missions.find(x=>x.id===id),c=data.study_chapters.find(x=>x.id===m?.chapter_id);if(!m)return;let settings=Object.fromEntries(data.settings.map(x=>[x.key,x.value])),minutes=+(settings.onboarding_minutes||45);$('dialogTitle').textContent='Focus · '+m.title;$('fields').innerHTML='<p>'+esc(m.description)+'</p><div class="focus-clock" id="focusClock">'+String(minutes).padStart(2,'0')+':00</div><details><summary>Chapter excerpt</summary><p class="sub">'+esc(data.chapter_excerpts?.[String(c?.id)]||'No extracted text is available for this chapter.')+'</p></details><div class="field"><label>Proof note or path</label><textarea id="focusProof" placeholder="What did you do and observe?"></textarea></div><div class="action-row"><button id="focusStart" class="primary">Start timer</button><button id="focusFinish">Finish & Add Proof</button></div>';$('formError').textContent='';$('dialog').showModal();let interval=null,end=0,focusStarted=0;$('focusStart').onclick=()=>{if(interval)clearInterval(interval);focusStarted=Date.now();end=focusStarted+minutes*60000;$('focusStart').textContent='Timer running';interval=setInterval(()=>{let left=Math.max(0,Math.ceil((end-Date.now())/1000));$('focusClock').textContent=String(Math.floor(left/60)).padStart(2,'0')+':'+String(left%60).padStart(2,'0');if(!left){clearInterval(interval);interval=null;$('focusStart').textContent='Timer complete'}},500)};$('focusFinish').onclick=async()=>{let proof=$('focusProof').value.trim();if(['Practice','Boss Project'].includes(m.mission_type)&&!proof){$('formError').textContent='Add a proof note before completing practice.';return}try{if(interval)clearInterval(interval);let elapsed=focusStarted?Math.max(1,Math.round((Date.now()-focusStarted)/60000)):0;if(elapsed)await campaignAction('work',{minutes:Math.min(elapsed,minutes),type:'Production / Building',note:'Campaign focus: '+m.title});await campaignAction('mission_complete',{id:m.id,study_done:true,practice_done:m.mission_type!=='Study',proof});$('dialog').close();await load();if(m.mission_type!=='Study'&&m.chapter_id)generateRecallFor(m.chapter_id);notify('Focus block and mission saved')}catch(e){$('formError').textContent=e.message}}}
function openCommandPalette(){submitAction=null;$('dialogTitle').textContent='Quick actions';$('fields').innerHTML='<input id="commandSearch" placeholder="Search views or actions" aria-label="Search commands"><div class="command-list">'+nav.flatMap(g=>g[1]).map(([name])=>'<button type="button" data-command-view="'+esc(name)+'">Open '+esc(name)+'</button>').join('')+'<button type="button" data-command="capture">Quick capture note</button><button type="button" data-command="ask">Ask AI about a book</button><button type="button" data-command="focus">Start today\'s first mission</button><button type="button" data-command="ship">Log shipped work</button><button type="button" data-command="recovery">Rebalance plan</button></div>';$('formError').textContent='';$('dialog').showModal();$('dialogForm').onsubmit=e=>e.preventDefault();$('commandSearch').oninput=e=>document.querySelectorAll('[data-command-view]').forEach(b=>b.hidden=!b.textContent.toLowerCase().includes(e.target.value.toLowerCase()))}
function modal(title,fields,action,extra={}){
 $("dialogTitle").textContent=title;$("formError").textContent="";
 $("fields").innerHTML=fields.map(f=>{
 let attrs='name="'+esc(f.name)+'" '+(f.type==="number"?'type="number"':'');
 let input=f.type==="select"?'<select '+attrs+'>'+f.options.map(o=>'<option '+(String(o)===String(f.value)?'selected':'')+'>'+esc(o)+'</option>').join("")+'</select>':
 f.type==="textarea"?'<textarea '+attrs+'>'+esc(f.value)+'</textarea>':'<input '+attrs+' type="'+esc(f.type)+'" value="'+esc(f.value)+'">';
 if(f.name==="study_domain"&&f.type==="select"){input='<input '+attrs+' list="study-domain-options" value="'+esc(f.value)+'"><datalist id="study-domain-options">'+f.options.map(o=>'<option value="'+esc(o)+'"></option>').join("")+'</datalist>';f.label="Subject or study area (choose or type)";}
 return '<div class="field"><label>'+esc(f.label)+'</label>'+input+'</div>';
 }).join("");
 if(action==="track"||action==="track_edit"||action==="chapter"||action==="chapter_edit"){const first=$("fields").querySelector('[name="lab_environment"]')?.closest(".field");if(first){const details=document.createElement("details");const summary=document.createElement("summary");summary.textContent="Optional specialist details";details.append(summary);first.before(details);["lab_environment","authorization_note","remediation_focus"].forEach(name=>{const field=$("fields").querySelector('[name="'+name+'"]')?.closest(".field");if(field)details.append(field);});}}
 submitAction=async fd=>{let v=Object.fromEntries(fd.entries());await save(action,{...v,...extra})};
 $("dialog").showModal();
}
function openAction(name,id){
 const F=field,T=(n,l,v="")=>F(n,l,"textarea",v),S=(n,l,opts,v=opts[0])=>F(n,l,"select",v,opts),D=(n,l,v)=>F(n,l,"date",v);
 let goal=data.goals.find(g=>g.id===id),chapter=data.study_chapters.find(c=>c.id===id),mission=data.study_missions.find(m=>m.chapter_id===id),track=data.study_tracks.find(t=>t.id===id);
 if(name==="goal")return modal("New priority",[F("title","Title"),S("type","Type",["Execution / Build","Learning / Prep"]),S("tier","Year",data.tiers,data.tiers[0]),T("deliverable","Concrete deliverable"),T("risk","Next calculated risk")],"goal");
 if(name==="ship"||name==="ship_goal")return modal("Log shipped artifact",[F("title","Title","text",goal?.title||""),S("tier","Year",data.tiers,data.tiers[(goal?.tier||1)-1]),T("deliverable","Deliverable",goal?.deliverable||""),T("problem","Problem solved"),T("value","Measurable value"),F("proof","Proof path or link"),T("risk","Risk taken"),T("skill","Demonstrable skill")],"ship",{goal_id:goal?.id});
 if(name==="work"||name==="timer")return modal(name==="timer"?"Focus block":"Log work block",[F("minutes","Minutes","number",60),S("type","Block type",["Production / Building","Passive Consumption"]),T("note","Output note")],name==="timer"?"__timer":"work");
 if(name==="risk")return modal("Log calculated risk",[F("action","Action"),F("level","Discomfort 1–10","number",5),T("outcome","Outcome / lesson")],"risk");
 if(name==="stop"||name==="excuse")return modal(name==="stop"?"Add deliberate stop":"Log avoided excuse",[T("item","Description")],name);
 if(name==="calendar")return modal("Schedule action",[F("title","Action"),D("date","Date",selectedDay),T("notes","Notes")],"calendar");
 if(name==="track"||name==="track_edit")return modal(name==="track"?"New track":"Track safety details",[...(name==="track"?[F("title","Track title")]:[]),S("study_domain","Study domain",["General","Networking","Web App Security","Cryptography","System Administration"],track?.study_domain||"General"),F("lab_environment","Local lab / environment","text",track?.lab_environment||""),T("authorization_note","Authorization reminder",track?.authorization_note||"Use only my own local lab or explicitly authorized training targets."),T("remediation_focus","Remediation / defense focus",track?.remediation_focus||"")],name,{id:track?.id});
 if(name==="chapter"||name==="chapter_edit"){
 if(name==="chapter"&&!trackId)return notify("Create a track first");
 return modal(name==="chapter"?"New chapter":"Edit chapter",[F("title","Title","text",chapter?.title||""),F("pages","Page range","text",chapter?.pages||""),T("study","Study task",chapter?.study||""),T("practice","Practice task",chapter?.practice||data.practice_default),S("study_domain","Study domain",["General","Networking","Web App Security","Cryptography","System Administration"],chapter?.study_domain||data.study_tracks.find(t=>t.id==trackId)?.study_domain||"General"),F("lab_environment","Local lab / environment","text",chapter?.lab_environment||""),T("authorization_note","Authorization reminder",chapter?.authorization_note||"Use only my own local lab or explicitly authorized training targets."),T("remediation_focus","Remediation / defense focus",chapter?.remediation_focus||""),...(name==="chapter"?[D("date","Scheduled date",selectedDay)]:[])],name,{track_id:trackId,id:chapter?.id})}
 if(name==="proof"){modal("Proof and notes",[T("proof","Proof note or path",chapter.proof),T("notes","Notes",mission.notes)],"checklist",{id,study_done:!!mission.study_done,practice_done:!!mission.practice_done});appendProofReviewButton(chapter.title,id,chapter.proof);return}
 if(name==="move_chapter")return modal("Reschedule mission",[D("date","New date",shift(mission.date,1)),S("decision","Second postponement decision",["","slice","drop"])],"move_chapter",{id,postpone:true});
 if(name==="project"){let choices=data.study_chapters.filter(c=>c.track_id===trackId);if(!choices.length)return notify("Add chapters first");modal("Create portfolio project",[F("title","Project title"),T("deliverable","Markdown deliverable"),F("chapters","Chapter IDs (2–3, comma separated): "+choices.map(c=>c.id+" "+c.title).join(" · "))],"project",{track_id:trackId});let b=document.createElement('button');b.type='button';b.textContent='Insert safe-lab report sections';b.onclick=()=>{$('dialogForm').elements.deliverable.value='# Scope & Authorization\n- Learning scope:\n- Authorization note:\n\n# Lab Setup\n- Isolated local environment:\n- Safe sample material:\n\n# Observation Summary\n- What I observed:\n\n# Root Cause\n- Concept or cause:\n\n# Remediation\n- Defensive improvement:\n\n# Lessons Learned\n- What I would improve next:\n- Proof path / screenshots:'};$('fields').appendChild(b);return}
 if(name==="review")return modal("90-Day Snapshot",data.questions.map((q,i)=>T("q"+i,q,i===0?data.shipped.filter(s=>s.date>=shift(data.today,-90)).map(s=>s.title).join(", "):"")),"review");
 if(name==="goal_detail"&&goal){return modal(goal.title,[F("progress","Progress %","number",goal.progress),T("risk","Next calculated risk",goal.risk||""),S("next","Action",["Update progress","Edit details","Ship","Postpone","Drop","Reactivate"])],"__goal",{id})}
}
function appendProofReviewButton(title,chapterId,initial=''){let b=document.createElement('button');b.type='button';b.className='small-btn';b.textContent='Review Proof with AI';$('fields').appendChild(b);let out=document.createElement('p');out.className='sub';$('fields').appendChild(out);b.onclick=async()=>{b.disabled=true;b.textContent='Reviewing…';try{let proof=$('dialogForm').elements.proof?.value||initial;let r=await studyJob('proof_review',{chapter_id:chapterId,title,proof});out.textContent=(r.offline?'Offline guide · ':'AI review · ')+r.text;if(r.warning)notify('Ollama offline; showing a local review guide.')}catch(e){notify('Proof review failed: '+e.message)}finally{b.disabled=false;b.textContent='Review Proof with AI'}}}
function startTimer(v){let seconds=Number(v.minutes)*60;if(!Number.isFinite(seconds)||seconds<=0)return notify("Enter positive minutes");
 const end=Date.now()+seconds*1000;let toast=$("toast");toast.classList.add("show");let interval=setInterval(async()=>{let left=Math.max(0,Math.ceil((end-Date.now())/1000));toast.textContent="Focus block · "+Math.floor(left/60)+":"+String(left%60).padStart(2,"0");if(!left){clearInterval(interval);try{await save("work",v)}catch(e){notify(e.message)}}},1000);
}
document.addEventListener("click",async e=>{let b=e.target.closest("button,a");if(!b)return;
 try{
 if(b.dataset.commandView){$('dialog').close();return navigate(b.dataset.commandView)}
 if(b.dataset.command==='ask'){ $('dialog').close();navigate('Study Planner');setTimeout(()=>document.getElementById('askQuestion')?.focus(),100);return}
 if(b.dataset.command==='capture'){$('dialog').close();setTimeout(()=>modal('Quick capture',[field('content','Note or question','textarea')],'inbox_add',{kind:'Note'}),0);return}
 if(b.dataset.command==='focus'){let m=data.daily_missions.find(x=>x.date===data.today&&x.status!=='Completed');if(!m)return notify('No open mission for today.');$('dialog').close();return startFocus(m.id)}
 if(b.dataset.command==='ship'){$('dialog').close();return openAction('ship')}
 if(b.dataset.command==='recovery'){$('dialog').close();return navigate('Campaign Roadmap')}
 if(b.dataset.nav)return navigate(b.dataset.nav);
 if(b.dataset.metric){let x=b.dataset.metric;if(x==="Shipped"||x==="Production"){metric=x;render()}else if(x==="Risk"){notify(data.diagnostic.label)}else navigate(x);return}
 if(b.dataset.day){selectedDay=b.dataset.day;return render()}
 if(b.dataset.call){let name=b.dataset.call;if(name.startsWith("go:")){
 const target=name.slice(3);
 if(target==="Risk"){notify(data.diagnostic.label);return}
 return navigate(target);
 }
 if(name==="calendarView"){calendarWeek=!calendarWeek;return render()}
 if(name==="today")selectedDay=data.today;else if(name==="prevDay")selectedDay=shift(selectedDay,-1);else if(name==="nextDay")selectedDay=shift(selectedDay,1);
 else if(name==="prevMonth"||name==="nextMonth"){let d=new Date(selectedDay+"T12:00:00");d.setDate(1);d.setMonth(d.getMonth()+(name==="nextMonth"?1:-1));selectedDay=iso(d)}
 else if(name==="pdfImport")return openPdfImport();
 else if(name==="ollamaSettings")return openOllamaSettings();
 else return openAction(name);return render()}
 if(b.dataset.op){let op=b.dataset.op,id=+b.dataset.id;
 if(op==="suggest")return suggestChapter(id);
 if(op==="lab_guide")return practicalLabGuide(id);
 if(op==="chapter_plan")return chapterPlan(id);
 if(op==="chapter_proof_review"){let c=data.study_chapters.find(x=>x.id===id);modal('Practice proof · '+c.title,[field('proof','Proof note or path','textarea',c.proof||'')],'checklist',{id,study_done:true,practice_done:true,notes:''});appendProofReviewButton(c.title,id,c.proof);return}
 if(op==="track_plan")return trackPlan(id);
 if(op==="activate")return await save("activate",{id});
 if(op==="complete"){await save("complete_chapter",{id});generateRecallFor(id);return}
 if(op==="track_edit")return openAction("track_edit",id);
 if(op==="track_toggle")return await save("track_active",{id,active:!data.study_tracks.find(t=>t.id===id).active});
 if(op==="calendar_toggle"){let t=data.calendar_tasks.find(t=>t.id===id);return await save("calendar_update",{id,date:t.date,done:!t.done})}
 if(op==="calendar_move"){let t=data.calendar_tasks.find(t=>t.id===id);return modal("Edit action",[
 field("title","Action","text",t.title),field("date","Date","date",t.date),field("notes","Notes","textarea",t.notes||"")],
 "calendar_update",{id,done:t.done})}
 if(op==="calendar_chapter"){let m=data.study_missions.find(x=>x.chapter_id===id);
 return modal("Reschedule chapter",[field("date","Date","date",m.date)],"move_chapter",{id,postpone:false})}
 return openAction(op,id)}
 }catch(err){notify(err.message)}
});
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(!$('dialog').open)openCommandPalette()}});
function checkReminder(){if(!data)return;let s=Object.fromEntries(data.settings.map(x=>[x.key,x.value]));if(s.reminders_enabled!=='1'||s.grace_day==='1')return;let now=new Date(),key='growthReminder_'+data.today;if(now.toTimeString().slice(0,5)!==(s.reminder_time||'09:00')||localStorage.getItem(key))return;localStorage.setItem(key,'1');let n=data.daily_missions.filter(m=>m.date===data.today&&m.status!=='Completed').length,week=shift(data.today,-((new Date(data.today+'T12:00:00').getDay()+6)%7)),passed=data.shipped.some(x=>x.date>=week&&x.date<=data.today),gate=passed?'PASS':'NEEDS SHIP';notify('Today: '+n+' campaign missions · Weekly ship gate: '+gate);if('Notification'in window&&Notification.permission==='granted')new Notification('My Path',{body:'Today: '+n+' campaign missions · Weekly ship gate: '+gate})}
setInterval(checkReminder,30000);
document.addEventListener("change",async e=>{let el=e.target;
 if(el.id==="trackSelect"){trackId=+el.value;return render()}
 if(el.dataset.check){let id=+el.dataset.id,m=data.study_missions.find(m=>m.chapter_id===id),c=data.study_chapters.find(c=>c.id===id);
 try{await save("checklist",{id,study_done:el.dataset.check==="study_done"?el.checked:!!m.study_done,practice_done:el.dataset.check==="practice_done"?el.checked:!!m.practice_done,proof:c.proof,notes:m.notes})}catch(err){notify(err.message);render()}}
});
$("dialogForm").onsubmit=async e=>{e.preventDefault();let fd=new FormData(e.target);
 try{let v=Object.fromEntries(fd.entries());
 // Convert display labels to the database's numeric year.
 if(v.tier)v.tier=data.tiers.indexOf(v.tier)+1;
 if(submitAction){await submitAction(new FormData());}
 }catch(err){$("formError").textContent=err.message}
};

$("dialogForm").onsubmit=async e=>{
 e.preventDefault();
 let v=Object.fromEntries(new FormData(e.target).entries());
 try{
  if(v.tier)v.tier=data.tiers.indexOf(v.tier)+1;
  // The modal stores the intended operation separately from the form fields.
  await submitAction(v);
  $("dialog").close();
 }catch(err){$("formError").textContent=err.message}
};
$("closeDialog").onclick=$("cancelDialog").onclick=()=>$("dialog").close();
$("quick").onclick=()=>openAction("goal");
function clock(){const d=new Date();$("clock").textContent=d.toLocaleTimeString(undefined,{hour:"2-digit",minute:"2-digit"});if(data&&iso(d)!==data.today&&!window.rolloverLoading){window.rolloverLoading=true;load().catch(e=>notify(e.message)).finally(()=>window.rolloverLoading=false)}}
clock();setInterval(clock,30000);

// Override the modal submit handler with validation appropriate to each workflow.
const originalModal=modal;
modal=function(title,fields,action,extra={}){
 originalModal(title,fields,action,extra);
 submitAction=async values=>{
  let v={...values,...extra};
  if(action==="goal"){
   const count=data.goals.filter(g=>g.status==="Active"&&g.type==="Execution / Build").length;
   if(v.type==="Execution / Build"&&count>=2){
    if(!confirm("Two execution priorities are active. Override the limit?"))throw Error("Priority not saved.");
    v.override=true;
   }
   if(v.type==="Learning / Prep"&&data.goals.filter(g=>g.status==="Active"&&g.type===v.type).length>=2&&!data.shipped.some(s=>s.date>=shift(data.today,-7))){
    if(!confirm("Tutorial Hell Lock: execute a deliverable first. Continue?"))throw Error("Priority not saved.");
   }
  }
  if(action==="project")v.chapters=String(v.chapters).split(",").map(x=>Number(x.trim()));
  if(action==="review")v.answers=data.questions.map((_,i)=>v["q"+i]||"");
  if(action==="__timer"){startTimer(v);return}
  if(action==="__goal"){
   if(v.next==="Edit details"){
    const g=data.goals.find(x=>x.id===v.id);
    $("dialog").close();
    setTimeout(()=>modal("Edit priority",[field("title","Title","text",g.title),
      field("type","Type","select",g.type,["Execution / Build","Learning / Prep"]),
      field("tier","Year","select",data.tiers[g.tier-1],data.tiers),
      field("deliverable","Concrete deliverable","textarea",g.deliverable),
      field("risk","Next calculated risk","textarea",g.risk||""),
      field("progress","Progress %","number",g.progress)],"goal_edit",{id:g.id}),0);
    return;
   }
   if(v.next==="Ship"){openActionAfterClose("ship_goal",v.id);return}
   if(v.next==="Postpone"){openPostpone(v.id);return}
   if(v.next==="Drop"){openDrop(v.id);return}
   if(v.next==="Reactivate"){await save("activate",{id:v.id});return}
   await save("goal_update",v);return;
  }
  if(action==="move_chapter"&&v.decision==="slice"){
   if(!confirm("Confirm you completed at least 30 minutes of practice today."))throw Error("Practice slice confirmation required.");
  }
  if(action==="move_chapter"&&data.study_missions.find(m=>m.chapter_id===v.id)?.postponed>=1&&!v.decision)
    throw Error("Choose a practice slice or deliberate drop.");
  const recallChapter=action==='mission_complete'&&v.practice_done?data.daily_missions.find(x=>x.id===+v.id)?.chapter_id:null;
  const activeBefore=action==='mission_complete'?data.study_tracks.filter(t=>t.active).map(t=>t.id).join(','):'';
  await save(action,v);
  if(action==='chapter'||action==='chapter_edit')setTimeout(()=>previewCurrentPlan().catch(e=>notify(e.message)),0);
  if(action==='mission_complete'&&activeBefore!==data.study_tracks.filter(t=>t.active).map(t=>t.id).join(','))setTimeout(()=>previewCurrentPlan().catch(e=>notify(e.message)),0);
  if(recallChapter)generateRecallFor(recallChapter);
 };
};
function openActionAfterClose(name,id){$("dialog").close();setTimeout(()=>openAction(name,id),0)}
function openDrop(id){$("dialog").close();setTimeout(()=>modal("Drop goal",[field("reason","Reason","textarea")],"drop",{id}),0)}
function openPostpone(id){
 $("dialog").close();
 setTimeout(()=>modal("Log postponement",[
  field("excuse","Excuse","select",data.excuses[0],data.excuses),
  field("decision","If postponed twice","select","",["","date","drop"]),
  field("date","Hard ship date","date",shift(data.today,7))
 ],"postpone",{id}),0);
}
load().catch(err=>{$("content").innerHTML=empty(err.message);notify(err.message)});
