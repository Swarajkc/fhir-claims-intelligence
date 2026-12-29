"use strict";
// The same renderer runs against FastAPI or the two embedded aggregate snapshots.
const el = id => document.getElementById(id);
const safe = x => String(x ?? "").replace(/[&<>"']/g, a => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"})[a]);
const pages = ["Overview","Financials","Services","Providers","Utilization","Data quality","Operations"];
const titles = ["Claims overview","Financial analytics","Service categories","Provider activity","Patient utilization","Data quality","Operations review"];
const metrics = {REPORTED_PAYMENT:"Reported payment",SUBMITTED:"Submitted",ELIGIBLE:"Eligible amount",BENEFIT:"Benefit payable",PAID_TO_PROVIDER:"Paid to provider",PAID_BY_PATIENT:"Paid by patient",MEMBER_LIABILITY:"Member liability",DEDUCTIBLE:"Deductible",COPAY:"Copay"};
const green="#0a8174", blue="#4e78bd", violet="#7970bd";
const colors=[green,blue,"#e2a248",violet,"#7ea7b9","#8897a1"];
const nf = new Intl.NumberFormat("en-US");
const num = n => nf.format(n);
const sum = (a,k) => a.reduce((s,r)=>s+Number(r[k]),0);
const pretty = x => x.toLowerCase().replaceAll("_"," ").replace(/(^|\s)[a-z]/g,m=>m.toUpperCase()).replaceAll("Eob","EOB");
const pct = (x,n)=> n?(x*100/n).toFixed(1)+"%":"Unavailable";
const empty = msg=>`<div class="empty">${safe(msg||"No observations in this selection.")}</div>`;
const icon = i => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${[
"M6 3h9l4 4v14H5V3h1M14 3v5h5M9 12h6M9 16h4","M3 6h18v13H3zM3 10h18M7 15h3",
"M20 7H5a2 2 0 1 1 0-4h13v4M3 5v14h18V7h-1M21 11h-6v4h6","M3 12h4l3-8 4 16 3-8h4",
"M12 8v4m0 4h.01M12 2 1.8 21h20.4Z"][i]}"/></svg>`;
let data, page=0, year="", metric="REPORTED_PAYMENT", currency="USD", severity="", tableData=[], fileName="", request=0;
// All additions and means use exact scaled integers. Convert only plotted coordinates to Number.
const scale=10n**16n;
function fixed(x){
  const [whole,frac=""]=String(x).split(".");
  return BigInt(whole)*scale+BigInt(frac.padEnd(16,"0").slice(0,16));
}
const total=a=>a.reduce((s,r)=>s+fixed(r.total_value),0n);
function money(value, divisor=1){
  if(value==null||!divisor) return "Unavailable";
  const denom=scale*BigInt(divisor), cents=(value*100n+denom/2n)/denom;
  return (currency==="USD"?"$":currency+" ")+num(cents/100n)+"."+String(cents%100n).padStart(2,"0");
}
const grouped=(a,key,val)=>{
  const m=new Map();
  for(const r of a) m.set(r[key],(m.get(r[key])||0)+r[val]);
  return [...m].sort((a,b)=>b[1]-a[1]);
};
const kpis=rows=>`<div class="kpis">${rows.map(([name,value,desc],i)=>`<article class="kpi"><div class="kname">${safe(name)}<span class="symbol">${icon(i)}</span></div><div class="big">${safe(value)}</div><div class="muted">${safe(desc)}</div></article>`).join("")}</div>`;
const card=(name,desc,body,action="")=>`<article class="card"><div class="row"><div><h2>${safe(name)}</h2><div class="sub">${safe(desc)}</div></div>${action}</div>${body}</article>`;
const grid=(a,b,equal=false)=>`<div class="grid ${equal?"equal":""}">${a}${b}</div>`;
const link=(p,text)=>`<button class="link" data-page="${p}">${safe(text)} →</button>`;
const option=(id,items,chosen,label)=>`<select aria-label="${safe(label)}" id="${id}">${items.map(([v,t])=>`<option value="${safe(v)}" ${chosen===v?"selected":""}>${safe(t)}</option>`).join("")}</select>`;
const warn=msg=>`<div class="note amber">${icon(4)}<div>${msg}</div></div>`;
function bars(groups, color=green){
  const high=Math.max(1,...groups.map(g=>g[1]));
  return groups.length?`<div class="bars">${groups.map(([k,v])=>`<div class="bar"><span>${safe(k)}</span><div class="track"><div class="fill" style="width:${100*v/high}%;background:${color}"></div></div><b>${num(v)}</b></div>`).join("")}</div>`:empty();
}
function ring(groups,label){
  const n=groups.reduce((t,x)=>t+x[1],0);
  if(!n)return empty();
  let acc=0;
  const stops=groups.map(([,v],i)=>`${colors[i]} ${acc}% ${acc+=100*v/n}%`).join(",");
  return `<div class="ringbox"><div class="ring" style="background:conic-gradient(${stops})"><div class="inner"><strong>${num(n)}</strong><span class="muted">${safe(label)}</span></div></div><div class="key">${groups.map(([k,v],i)=>`<div class="datum"><span><i class="dot" style="background:${colors[i]}"></i>${safe(pretty(k))}</span><b>${num(v)}</b></div>`).join("")}</div></div>`;
}
function table(headers,rows){
  return rows.length?`<div class="scroll section"><table><thead><tr>${headers.map(k=>`<th>${safe(k)}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(v=>`<td>${safe(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`:empty();
}
function chart(rows,timeKey,amountKey,isMoney=false){
  const dates=rows.filter(x=>x[timeKey]!=="UNKNOWN");
  if(!dates.length)return empty(isMoney?"No dated observations for this measure.":"No dated records.");
  const years=[...new Set(dates.map(r=>r[timeKey].slice(0,4)))].sort();
  const monthly=years.length===1;
  const lo=+years[0], hi=+years.at(-1);
  const keys=monthly?Array.from({length:12},(_,i)=>years[0]+"-"+String(i+1).padStart(2,"0")):
    (hi-lo>110?years:Array.from({length:hi-lo+1},(_,i)=>String(lo+i)));
  const values=new Map();
  for(const row of dates){
    const t=row[timeKey].slice(0,monthly?7:4);
    values.set(t,(values.get(t)??0n)+(isMoney?fixed(row[amountKey]):BigInt(row[amountKey])));
  }
  const numeric=v=>Number(v)/(isMoney?Number(scale):1);
  const peak=Math.max(1,...[...values.values()].map(numeric));
  const base=10**Math.floor(Math.log10(peak)), max=Math.ceil(peak/base*2)/2*base;
  const mobile=window.innerWidth<520, W=mobile?470:795, H=mobile?262:238, L=mobile?78:73, B=H-34, P=12, step=(W-L-7)/keys.length;
  const tick=v=>(isMoney&&currency==="USD"?"$":"")+new Intl.NumberFormat("en",{notation:"compact",maximumFractionDigits:2}).format(v);
  let svg="";
  for(let i=0;i<5;i++){
    const y=B-(B-P)*i/4;
    svg+=`<path d="M${L} ${y}H${W-6}" stroke="#e2eaed" stroke-dasharray="${i?"4 4":"0"}"/><text x="${L-11}" y="${y+4}" text-anchor="end">${tick(max*i/4)}</text>`;
  }
  const stride=monthly?(mobile?2:1):Math.ceil(keys.length/(mobile?6:12));
  for(const [i,k] of keys.entries()){
    const x=L+(i+.5)*step, amount=values.get(k), bw=Math.min(step*.7,43);
    const height=amount===undefined?0:(B-P)*numeric(amount)/max;
    const tag=monthly?["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][i]:k;
    const detail=amount===undefined?"No observations":(isMoney?money(amount):num(amount));
    const info=k+" · "+detail;
    if(i%stride===0)svg+=`<text x="${x}" y="${B+24}" text-anchor="middle">${tag}</text>`;
    if(amount!==undefined)svg+=`<rect rx="${Math.min(4,bw/3)}" x="${x-bw/2}" y="${B-Math.max(height,2)}" width="${bw}" height="${Math.max(height,2)}" fill="${isMoney?green:blue}"/>`;
    svg+=`<rect class="hover" tabindex="0" data-tip="${safe(info)}" aria-label="${safe(info)}" x="${x-step/2}" y="4" width="${step}" height="${B}" fill="#285677"/>`;
  }
  return `<div class="plot"><svg viewBox="0 0 ${W} ${H}" role="group" aria-label="${monthly?"Monthly":"Yearly"} totals">${svg}</svg><div class="tip" hidden></div></div>`;
}
function qualityTable(a){
  return table(["Check","Population","Affected","Reviewed","Rate"],a.map(r=>[
    pretty(r.rule_code),r.population,num(r.affected),num(r.denominator),pct(r.affected,r.denominator)]));
}
// Only the selected pair changes. The trend and action list describe the release.
let pairIndex = 0;
function reviewPanel() {
  const {comparisons, workload:w, unknown_active:unknown, cutoff_month:cutoff} = data.review;
  const a = comparisons[pairIndex];
  const fmt = (x, signed=false) => {
    const [whole, cents] = String(x).replace(/^-/, "").split(".");
    const sign = x.startsWith("-") ? "−" : (signed && x!=="0.00" ? "+" : "");
    return sign + (a.currency==="USD"?"$":a.currency+" ") + num(BigInt(whole))+"."+cents;
  };
  const selected = option("pair",comparisons.map((v,i)=>[String(i),v.currency+"   "+v.prior+" → "+v.month]),String(pairIndex),"Payment comparison");
  const effects = a ? [["More or fewer observations",a.volume],["Change in average",a.average]] : [];
  const max = Math.max(1,...effects.map(x=>Math.abs(Number(x[1]))));
  const payment = a ? card("What changed reported payments?", "Billing month  ·  "+a.currency+"  ·  recorded zeros included",
    `<div class="impact"><div><strong>${safe(fmt(a.delta,true))}</strong><div class="sub">Net change</div></div>
      <div class="flow"><span>${safe(a.prior)}<b>${safe(fmt(a.old_amount))}</b></span><i>→</i>
      <span>${safe(a.month)}<b>${safe(fmt(a.new_amount))}</b></span></div></div>`+
    effects.map(([title,v])=>`<div class="effect"><span>${title}</span><div class="changeTrack">
      <i class="${Number(v)<0?"loss":"gain"}" style="width:${Math.abs(Number(v))/max*50}%"></i></div><b>${safe(fmt(v,true))}</b></div>`).join("")+
    `<p class="explain">Reports with a payment went from <b>${num(a.before)} to ${num(a.after)}</b>.
       Their average changed from <b>${safe(fmt(a.old_mean))} to ${safe(fmt(a.new_mean))}</b>.
       The first effect holds the earlier average fixed. The second applies the new average to the later count.</p>
       <div class="action"><b>Finance</b> · ${num(a.missing_dates)} of ${num(a.after)} later payments lack a payment date. Check reversals, recipients and dates against remittances before explaining cash movement.</div>`,selected)
    : card("Payment comparison","Billing month",empty("No two consecutive prior months with reported payments in one currency."));
  const trials = w.trials;
  const modelLabel = w.method==="linear"?"Linear regression":"Previous month";
  let planning;
  if(w.forecast==null) {
    planning=card("Workload estimate","Active EOBs by billing month",empty("Estimate withheld. Require 10 consecutive months with at least 30 active reports each. This release has "+w.months+" qualifying months at the end of its history.")+
      '<div class="action"><b>Operations</b> · Check month coverage and late arrivals. Missing months cannot be counted as zero.</div>');
  } else {
    const high=Math.max(1,...trials.flatMap(t=>[t.actual,t.estimate]));
    const graph=trials.map(t=>`<div class="trial" title="${safe(t.month)} · Actual ${t.actual} · Regression ${t.estimate}"><div><i style="height:${100*t.actual/high}%"></i><i style="height:${100*t.estimate/high}%"></i></div><span>${safe(t.month.slice(2).replace("-","/"))}</span></div>`).join("");
    planning=card("Workload estimate","Active EOBs  ·  "+modelLabel,
      `<div class="estimate"><strong>${num(w.forecast)}</strong><span>reports for ${safe(w.target)}<br><b>${w.historical?"Historical exercise":"Experimental estimate"}</b></span></div>
      <div class="trialplot" aria-hidden="true">${graph}</div>
      <div class="legend"><i class="dot" style="background:#08796e"></i>Actual<i class="dot" style="background:#a5b8da"></i>Regression · YY/MM</div>
      <p class="explain">Average error over ${trials.length} test months was <b>${w.regression_mae}</b> reports for regression and <b>${w.naive_mae}</b> for repeating the previous count.</p>
      <div class="action"><b>Operations</b> · Check staffing assumptions against receipt dates and processing times. Billing volume alone cannot set headcount.</div>`);
  }
  const assignments = [
    ["MISSING_PAYMENT_DATE","Finance","Match payment dates to remittances."],
    ["CLAIM_TOTAL_DISAGREES","Claims operations","Verify adjustments against the original submission."],
    ["POSSIBLE_DUPLICATE_EOB","Payment integrity","Check replacement history before counting a duplicate."],
    ["UNMAPPED_SERVICE","Coding team","Review missing code mappings and recheck category shares."],
    ["PAYMENT_ABOVE_SUBMITTED","Finance","Confirm currency, field semantics and reversals."],
    ["MISSING_PROVIDER","Network team","Check the submitting system and provider directory."]
  ];
  const tasks=assignments.map(([id,owner,next])=>{
    const r=data.quality.find(t=>t.rule_code===id);
    return r?.affected ? [owner,pretty(id),num(r.affected)+" / "+num(r.denominator),pct(r.affected,r.denominator),next] : null;
  }).filter(Boolean);
  const triage=card("Review assignments","Across the snapshot · suggested owners · counts can overlap",
    table(["Team","Review","Affected / eligible","Rate","Next check"],tasks),link(5,"Inspect all rules"));
  const history=trials.length?card("How the model performed","Walk-forward test · each estimate uses only the preceding six months of this snapshot",
    table(["Billing month","Active EOBs","Regression","Previous month","Absolute regression error"],trials.map(t=>[t.month,t.actual,t.estimate,t.baseline,t.error]))+
    `<p class="explain">Each test refits a straight line to six monthly counts. A tie or larger average error selects the previous count. The test uses revised historical records and cannot measure late arrivals in real time. No confidence interval or staffing decision is implied.</p>`):"";
  tableData=trials;
  return grid(payment,planning,true)+triage+history+
    `<p class="muted">Model ${safe(w.model)} · Excludes ${num(unknown)} active reports without a billing month. Both comparisons and workload exclude ${safe(cutoff)} and later months. Reported amounts are distinct from settled cash.</p>`;
}

function render(){
  if(!data)return;
  const m=data.meta, full=page>=4, byMonth=(rows,k)=>rows.filter(r=>!year||r[k].startsWith(year+"-"));
  const c=byMonth(data.claims,"billing_month"), p=byMonth(data.providers,"billing_month");
  const s=byMonth(data.services,"service_month");
  const finances=byMonth(data.financials,"billing_month").filter(r=>r.currency===currency);
  const funds=k=>finances.filter(r=>r.metric_code===k);
  const q=data.quality, rule=(name,pop)=>q.find(x=>x.rule_code===name&&(!pop||x.population===pop));
  const rejected=rule("QUARANTINED","ExplanationOfBenefit current"), over=rule("PAYMENT_ABOVE_SUBMITTED");
  const active=c.filter(r=>r.status==="active"), n=sum(active,"eob_count"), lines=sum(s,"line_count");
  const pay=funds("REPORTED_PAYMENT"), submitted=funds("SUBMITTED"), chosen=funds(metric);
  const amt=x=>x.length?money(total(x)):"Unavailable";
  const tally=x=>num(sum(x,"observed_eobs"))+" EOBs with a value";
  const mixed=over?.affected>0;
  const note=mixed?warn(`<b>Payment review</b> · Across this snapshot, ${num(over.affected)} of ${num(over.denominator)} comparable EOBs report more than submitted. These test amounts need review before anyone interprets them as spending.`):"";
  const yearLabel=year||"All years";
  const financialChart=card(metric==="REPORTED_PAYMENT"?"Reported payments":metrics[metric],
      "By billing period · "+currency+" · "+yearLabel,
      chart(chosen,"billing_month","total_value",true)+`<div class="muted small">${num(sum(chosen.filter(x=>x.billing_month==="UNKNOWN"),"observed_eobs"))} observations without a billing month excluded from the plot. Gaps indicate no observations.</div>`,
      option("metric",Object.entries(metrics),metric,"Financial measure"));
  const qfocus=["PAYMENT_ABOVE_SUBMITTED","MISSING_PAYMENT_DATE","POSSIBLE_DUPLICATE_EOB","UNMAPPED_SERVICE"].map(x=>rule(x)).filter(Boolean);
  const categories=grouped(s,"service_group","line_count");
  const providerRanks=grouped(p,"provider_alias","active_eobs");
  const period=full?"Entire snapshot":yearLabel;
  el("nav").innerHTML=pages.map((v,i)=>`<button class="${page===i?"active":""}" data-page="${i}" ${page===i?'aria-current="page"':""}>${v}</button>`).join("");
  el("title").textContent=titles[page];
  el("yearbox").hidden=full;
  el("context").innerHTML=`<span class="status">Checks passed</span> &nbsp;·&nbsp; ${m.packaged?"Sample":"Local run"} &nbsp;·&nbsp; ${num(m.reconciled.ExplanationOfBenefit)} source EOBs &nbsp;·&nbsp; ${num(rejected.affected)} quarantined &nbsp;·&nbsp; ${period}`;
  el("stamp").textContent=(m.packaged?"Packaged sample · ":"Local run · ")+"Data through "+m.as_of_utc.slice(0,16).replace("T"," ")+" UTC  ·  Release "+m.snapshot_id.slice(0,8);
  let html="";
  if(page===0){
    tableData=c;
    html=kpis([["Active EOBs",num(n),num(sum(c,"eob_count"))+" accepted across statuses"],
               ["Submitted · "+currency,amt(submitted),tally(submitted)],["Reported payments · "+currency,amt(pay),tally(pay)],
               ["Service lines",num(lines),"Active EOBs · service period"]])+note+
      `<div class="worklink"><span><b>Operations review</b> &nbsp; Separate payment changes from workload trends and see who should investigate.</span>${link(6,"Open review")}</div>`+
      grid(financialChart,card("Claim mix","Active EOBs by claim type",ring(grouped(active,"claim_type","eob_count"),"active EOBs")+
        `<div class="muted small">${grouped(c,"status","eob_count").map(([k,v])=>safe(pretty(k))+" "+num(v)).join(" &nbsp;·&nbsp; ")}</div>`))+
      grid(card("Service mix","Active lines by service category",bars(categories.slice(0,5)),link(2,"All services")),
           card("Quality checks","Entire snapshot · affected records",table(["Rule","Affected","Rate"],qfocus.map(r=>[pretty(r.rule_code),num(r.affected),pct(r.affected,r.denominator)])),link(5,"All checks")),true)+
      grid(card("EOB volume","Active reports by billing period",chart(active,"billing_month","eob_count")),
           card("Provider volume","Five largest groups · active EOBs",bars(providerRanks.slice(0,5),blue),link(3,"All providers")));
  }else if(page===1){
    tableData=chosen;
    const observed=sum(chosen,"observed_eobs");
    html=`<div class="row"><span class="muted">Active, completed EOBs · one currency at a time</span>${option("currency",[...new Set(data.financials.map(r=>r.currency))].map(c=>[c,c]),currency,"Currency")}</div>`+
      kpis([[metrics[metric],amt(chosen),currency+" · billing period"],["Average per observed EOB",money(total(chosen),observed),num(observed)+" observations"],
            ["Recorded zeros",num(sum(chosen,"zero_eobs")),"Included in average"],["Dated payments",pct(sum(pay,"dated_payments"),sum(pay,"observed_eobs")),"Of reported payments"]])+note+
      grid(financialChart,card("Available measures","Overlapping definitions · never add these totals",table(["Measure","EOBs","Total"],Object.keys(metrics).filter(k=>funds(k).length).map(k=>[metrics[k],num(sum(funds(k),"observed_eobs")),amt(funds(k))]))))+
      card("Monthly detail",metrics[metric]+" · "+currency+" · a missing metric is unavailable",table(["Billing month","EOBs","Zeros","Average","Amount"],chosen.map(r=>[r.billing_month,num(r.observed_eobs),num(r.zero_eobs),money(fixed(r.total_value),r.observed_eobs),money(fixed(r.total_value))])));
  }else if(page===2){
    tableData=s;
    html=grid(card("Service volume","Active lines by service period",chart(s,"service_month","line_count")),
      card("Service mix",num(lines)+" active lines",bars(categories)))+
      card("Service detail","Distinct EOB counts overlap across categories. Missing mappings remain visible.",
      table(["Service month","Category","Lines","Distinct EOBs"],s.map(r=>[r.service_month,r.service_group,num(r.line_count),num(r.distinct_eobs)])));
  }else if(page===3){
    tableData=p;
    function ranking(type){
      const a=grouped(p.filter(r=>!type||r.provider_type===type),"provider_alias","active_eobs");
      return table(["Alias","Type","Active EOBs","Share of total"],a.map(([k,v])=>[k,p.find(r=>r.provider_alias===k).provider_type,num(v),pct(v,n)]));
    }
    html=grid(card("Responsible providers","Includes unlinked reports · "+num(n)+" active EOBs",`<div id="ranking">${ranking("")}</div>`,
      option("providerType",[["","All types"],...[...new Set(p.map(r=>r.provider_type))].map(x=>[x,x])],"","Provider type")),
      card("Top provider groups","Local aliases · reference-based grouping",bars(providerRanks.slice(0,12),blue)));
    window.redrawRanking=type=>{tableData=p.filter(r=>!type||r.provider_type===type);el("ranking").innerHTML=ranking(type);};
  }else if(page===4){
    const u=tableData=data.utilization, bands=["0","1","2–4","5–9","10+"];
    const counts=(key,b)=>sum(u.filter(r=>r[key]===b),"patients");
    const a=sum(u,"patients"), z=counts("claims_band","0"),e=counts("visits_band","0");
    html=kpis([["Linked patients",num(a),"Any qualifying activity"],["With active EOBs",num(a-z),"One or more reports"],["With encounters",num(a-e),"One or more finished visits"],["Both activities",num(a-z-e),"Shared patient reference"]])+
      grid(card("EOBs per patient","Patients by number of active EOBs",bars(bands.map(b=>[b+" EOBs",counts("claims_band",b)]))),
        card("Encounters per patient","Patients by number of finished encounters",bars(bands.map(b=>[b+" visits",counts("visits_band",b)]),blue)),true)+
      card("Utilization by activity","Aggregate patient counts only. Encounters may be independent of billed services.",table(["EOBs / visits",...bands],bands.map(b=>[b,...bands.map(v=>num(sum(u.filter(r=>r.claims_band===b&&r.visits_band===v),"patients")))])));
  }else if(page===6){
    html=note+reviewPanel();
  }else{
    const subset=q.filter(r=>!severity||r.severity===severity).sort((a,b)=>b.affected-a.affected);
    tableData=subset;
    const dupe=rule("POSSIBLE_DUPLICATE_EOB"), unmapped=rule("UNMAPPED_SERVICE");
    html=kpis([["Quarantined EOBs",num(rejected.affected),pct(rejected.affected,rejected.denominator)+" of source EOBs"],
      ["Duplicate candidates",pct(dupe.affected,dupe.denominator),num(dupe.denominator)+" eligible EOBs"],
      ["Unmapped services",num(unmapped.affected),pct(unmapped.affected,unmapped.denominator)+" of active lines"],
      ["Pipeline checks",num(Object.keys(m.checks).length)+" passed",m.foreign_keys_checked+" key relationships verified"]])+note+
      card("Quality by population","Rule counts overlap. Unavailable means the comparison had no eligible observations.",
           qualityTable(subset),option("severity",[["","All severities"],["ERROR","Errors"],["WARNING","Warnings"]],severity,"Severity"));
  }
  fileName=[ "claims","financials","services","providers","utilization","quality","workload_history" ][page];
  el("panels").innerHTML=html;
  el("download").hidden=!m.packaged;
  el("download").disabled=tableData.length===0||!m.packaged;
  el("download").textContent=page===6?"Export model tests":"Export CSV";
  el("download").title="Download "+fileName+" rows for this selection";
  document.querySelectorAll("[data-tip]").forEach(r=>{
    const box=r.closest(".plot"),tip=box.querySelector(".tip");
    const show=()=>{tip.textContent=r.dataset.tip;tip.hidden=false;tip.style.top="10px";tip.style.left=Math.max(0,Math.min(box.offsetWidth-tip.offsetWidth,r.getBoundingClientRect().x-box.getBoundingClientRect().x+15))+"px";};
    r.onfocus=r.onpointerenter=show;r.onblur=r.onpointerleave=()=>tip.hidden=true;
  });
}

async function loadSource(){
  const id=++request, source=el("source").value;
  data=null;el("download").disabled=true;el("context").textContent="Loading verified summaries…";
  el("panels").innerHTML="";
  try{
    let result;
    if(window.OFFLINE)result=window.OFFLINE[source];
    else{
      const r=await fetch("/api/v1/panels?source="+source);
      if(!r.ok)throw new Error("No release");
      result=await r.json();
    }
    if(id!==request)return;
    data=result;pairIndex=0;year="";severity="";metric="REPORTED_PAYMENT";
    const currencies=[...new Set(data.financials.map(r=>r.currency))];
    currency=currencies.includes("USD")?"USD":currencies[0];
    const years=new Set([...data.claims,...data.services].map(r=>(r.billing_month||r.service_month).slice(0,4)).filter(x=>/^\d{4}$/.test(x)));
    el("year").innerHTML='<option value="">All years</option>'+[...years].sort().reverse().map(y=>`<option>${y}</option>`).join("");
    render();
  }catch(e){
    if(id===request){
      el("context").textContent="No verified summary available";
      el("panels").innerHTML=empty("Check the local release or switch sources.");
      el("stamp").textContent="";
      console.error(e);
    }
  }
}
document.addEventListener("click",e=>{
  const btn=e.target.closest("[data-page]");
  if(btn){page=Number(btn.dataset.page);render();window.scrollTo(0,0);document.querySelector("nav .active")?.scrollIntoView({block:"nearest",inline:"center"});}
});
document.addEventListener("change",e=>{
  const v=e.target.value;
  switch(e.target.id){
    case "source": loadSource();return;
    case "year": year=v;break;
    case "metric": metric=v;break;
    case "currency": currency=v;break;
    case "pair": pairIndex=Number(v);break;
    case "severity": severity=v;break;
    case "providerType": window.redrawRanking(v);return;
    default:return;
  }
  render();
});
el("help").onclick=()=>el("definitions").showModal();
el("close").onclick=()=>el("definitions").close();
el("download").onclick=()=>{
  if(!data?.meta.packaged||!tableData.length)return;
  const encode=v=>{
    let s=String(v??"");
    if(/^\s*[=+\-@]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  const cols=Object.keys(tableData[0]);
  const text=[cols.join(","),...tableData.map(r=>cols.map(k=>encode(r[k])).join(","))].join("\r\n");
  const link=document.createElement("a");
  link.download=[data.meta.source,fileName,data.meta.snapshot_id.slice(0,8)].join("-")+".csv";
  link.href=URL.createObjectURL(new Blob([text],{type:"text/csv;charset=utf-8;"}));
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),500);
};
loadSource();
