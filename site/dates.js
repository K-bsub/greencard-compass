// The Dates page: three choices and a period, the latest cutoff, its history, and a table.
import {drawChart} from "./chart.js";
import {change,isDate,longMonth,monthNumber,shown} from "./format.js";

const $=id=>document.getElementById(id);
const DEFAULT={table:"FAD",category:"EB2",country:"IND",years:"all"};
const FIELDS=Object.keys(DEFAULT);
const loaded=new Map();
let index,drawn;  // drawn: what the chart shows now, to draw it again at another width

async function getJSON(url){
  const response=await fetch(url);
  if(!response.ok)throw new Error(`${url}: ${response.status}`);
  return response.json();
}
function series(name){
  if(!loaded.has(name)){
    const request=getJSON(`data/series/${name}.json`);
    request.catch(()=>loaded.delete(name));  // so that it can be tried again
    loaded.set(name,request);
  }
  return loaded.get(name);
}

// --- The choices ---

const lastOf=(table,category,country)=>index.series[`${table}-${category}-${country}`]?.[1];

function option(value,text){
  const element=document.createElement("option");
  element.value=value;element.textContent=text;
  return element;
}
function group(label,options){
  const element=document.createElement("optgroup");
  element.label=label;
  element.append(...options);
  return element;
}
/** Offer only what the bulletin has had, and keep the choice when it is still there */
function fill(select,content,wanted,otherwise){
  select.replaceChildren(...content);
  const values=[...select.options].map(o=>o.value);
  select.value=[wanted,otherwise].find(v=>values.includes(v))??values[0];
}
function fillChoices(wanted){
  fill($("table"),Object.entries(index.tables).map(([code,{name}])=>option(code,name)),wanted.table,DEFAULT.table);
  const table=$("table").value,groups={employment:[],family:[],ended:[]};
  for(const [code,{name,kind}] of Object.entries(index.categories)){
    const lasts=Object.keys(index.countries).map(c=>lastOf(table,code,c)).filter(Boolean);
    if(lasts.length)groups[lasts.includes(index.latest)?kind:"ended"].push(option(code,name));
  }
  fill($("category"),[group("Employment",groups.employment),group("Family",groups.family),
    ...groups.ended.length?[group("No longer in the bulletin",groups.ended)]:[]],wanted.category,DEFAULT.category);
  const category=$("category").value,current=$("category").selectedOptions[0].parentElement.label;
  fill($("country"),Object.entries(index.countries).flatMap(([code,name])=>{
    const last=lastOf(table,category,code);
    if(!last)return [];
    const over=last!==index.latest&&current!=="No longer in the bulletin";
    return [option(code,over?`${name} (until ${longMonth(monthNumber(last))})`:name)];
  }),wanted.country,"ROW");
  fill($("years"),[...$("years").options],wanted.years,DEFAULT.years);
}
const chosen=()=>Object.fromEntries(FIELDS.map(field=>[field,$(field).value]));

/** The address keeps the choice, so that it can be shared or saved */
function writeAddress(choice){
  const query=new URLSearchParams(FIELDS.filter(f=>f!=="years"||choice.years!==DEFAULT.years).map(f=>[f,choice[f]]));
  try{
    history.replaceState(null,"",`?${query}`);
  }catch{}  // browsers refuse after many changes in a short time
}

// --- The answer ---

function showLatest(first,values){
  const now=values.at(-1),before=values.at(-2),last=first+values.length-1;
  const ended=last!==monthNumber(index.latest),moved=change(before,now);
  $("latest-heading").textContent=ended?"Last cutoff":"Latest cutoff";
  $("latest").textContent=shown(now);
  const notes=[`${longMonth(last)} bulletin.`];
  if(ended)notes.push("It is not in the bulletin after that.");
  if(now==="C")notes.push("No cutoff: everyone in this category can go ahead.");
  if(now==="U")notes.push("No visas can be given for now.");
  if(moved==="No change")notes.push("No change from the month before.");
  else if(moved&&isDate(now)&&isDate(before))notes.push(`${moved} from the month before.`);
  else if(moved)notes.push(`The month before was ${shown(before)}.`);
  $("latest-note").textContent=notes.join(" ");
}
function showTable(first,values,before){
  const rows=values.map((value,i)=>{
    const row=document.createElement("tr"),month=document.createElement("th");
    month.scope="row";month.textContent=longMonth(first+i);
    row.append(month,...[shown(value),change(i?values[i-1]:before,value)].map(text=>{
      const cell=document.createElement("td");
      cell.textContent=text;
      return cell;
    }));
    return row;
  });
  $("rows").replaceChildren(...rows.reverse());
}
function redraw(){
  if(drawn&&$("chart").clientWidth!==drawn.width){
    drawn.width=$("chart").clientWidth;
    drawChart($("chart"),drawn);
  }
}

let asked=0;
async function update(){
  const mine=++asked,choice=chosen();
  writeAddress(choice);
  $("result").setAttribute("aria-busy","true");
  try{
    const data=await series(`${choice.table}-${choice.category}-${choice.country}`);
    if(mine!==asked)return;  // another choice was made meanwhile
    const first=monthNumber(data.first),values=data.values;
    const country=index.countries[choice.country],category=index.categories[choice.category].name;
    const skip=choice.years==="all"?0:Math.max(0,values.length-12*choice.years);
    const part=values.slice(skip),span=`${longMonth(first+skip)} to ${longMonth(first+values.length-1)}`;

    showLatest(first,values);
    showTable(first+skip,part,values[skip-1]);
    $("title").textContent=`${category}, ${country}`;
    $("span").textContent=`${index.tables[choice.table].name}, ${span}`;
    $("key-date").hidden=!part.some(isDate);
    $("key-current").hidden=!part.includes("C");
    $("key-unavailable").hidden=!part.includes("U");
    document.title=`${category}, ${country} · GreenCard Compass`;
    $("status").hidden=true;
    $("result").hidden=false;
    drawn={first:first+skip,values:part,before:values[skip-1],
      label:`${category}, ${country}. ${index.tables[choice.table].name} by month. Use the arrow keys to read each month.`};
    redraw();
  }catch(error){
    if(mine===asked)fail(error);
  }finally{
    if(mine===asked)$("result").removeAttribute("aria-busy");
  }
}
function fail(error){
  console.error(error);
  $("status").textContent="The dates could not be loaded. Please try again in a few minutes.";
  $("status").hidden=false;
  $("result").hidden=true;
}

async function start(){
  try{
    index=await getJSON("data/index.json");
  }catch(error){
    fail(error);
    return;
  }
  fillChoices({...DEFAULT,...Object.fromEntries(new URLSearchParams(location.search))});
  $("choices").hidden=false;
  $("choices").addEventListener("change",()=>{fillChoices(chosen());update()});
  $("choices").addEventListener("submit",event=>event.preventDefault());
  new ResizeObserver(redraw).observe($("chart"));
  update();
}
start();
