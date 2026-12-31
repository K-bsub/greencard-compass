// The Dates page: three choices and a period, the latest cutoff, its history, and a table.
import {drawChart} from "./chart.js";
import {change,isDate,longMonth,monthNumber,shown,shownShort} from "./format.js";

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
/** Which table USCIS accepts, for people who apply inside the United States */
function showFiling(){
  const month=longMonth(monthNumber(index.latest)),name=code=>index.tables[code].name;
  const {family,employment}=index.filing;
  $("filing").textContent=!family||!employment
    ?`We don't know yet which table USCIS accepts in ${month}. Its page will say.`
    :family===employment?`USCIS accepts the ${name(family)} table in ${month}, for family and employment.`
    :`In ${month} USCIS accepts the ${name(family)} table for family, and ${name(employment)} for employment.`;
}

// --- Every category and country in the latest month ---

const moves=(now,before)=>before===null||now===before?""
  :isDate(now)&&isDate(before)?change(before,now):`Was ${shownShort(before)}`;

function showMonth(choice){
  const name=(category,country)=>`${choice.table}-${category}-${country}`;
  const all=Object.keys(index.now).filter(key=>key.startsWith(choice.table));
  const countries=Object.keys(index.countries).filter(c=>all.some(key=>key.endsWith(`-${c}`)));
  const cell=(tag,text,scope)=>{
    const element=document.createElement(tag);
    if(text)element.textContent=text;
    if(scope)element.scope=scope;
    return element;
  };
  const head=document.createElement("tr");
  head.append(cell("th","Category","col"),...countries.map(c=>cell("th",index.countries[c],"col")));
  $("month-head").replaceChildren(head);

  const count={Forward:0,Back:0,other:0};
  const row=code=>{
    const line=document.createElement("tr"),label=cell("th","","row"),full=index.categories[code].name;
    const space=full.indexOf(" ");
    label.append(cell("b",full.slice(0,space)),cell("span",full.slice(space)));
    line.append(label,...countries.map(country=>{
      const box=document.createElement("td"),values=index.now[name(code,country)];
      if(!values)return box;
      const link=cell("a",shownShort(values[0])),moved=moves(...values);
      link.href=`?${new URLSearchParams({...choice,category:code,country})}`;
      if(code===choice.category&&country===choice.country)link.setAttribute("aria-current","true");
      box.append(link);
      if(moved){
        const word=moved.split(" ")[0];
        count[word in count?word:"other"]++;
        box.append(cell("span",moved));
      }
      return box;
    }));
    return line;
  };
  $("month-table").querySelectorAll("tbody").forEach(body=>body.remove());
  for(const [kind,title] of [["employment","Employment"],["family","Family"]]){
    const body=document.createElement("tbody"),line=document.createElement("tr");
    const heading=cell("th","","rowgroup");
    heading.append(cell("b",title));
    heading.colSpan=countries.length+1;
    line.append(heading);
    body.append(line,...Object.keys(index.categories)
      .filter(code=>index.categories[code].kind===kind&&countries.some(c=>index.now[name(code,c)])).map(row));
    $("month-table").append(body);
  }
  const month=longMonth(monthNumber(index.latest)),same=all.length-count.Forward-count.Back-count.other;
  $("month-title").textContent=`${month}: every category and country`;
  $("month-note").textContent=`${index.tables[choice.table].name}. Since the month before, ${count.Forward} moved `
    +`forward, ${count.Back} moved back${count.other?`, ${count.other} changed to or from a letter`:""} and ${same} `
    +"stayed the same. Choose a date to see its history.";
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
  showMonth(choice);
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
  showFiling();
  $("which").hidden=false;
  $("month").hidden=false;
  $("choices").addEventListener("change",()=>{fillChoices(chosen());update()});
  $("choices").addEventListener("submit",event=>event.preventDefault());
  new ResizeObserver(redraw).observe($("chart"));
  update();
}
start();
