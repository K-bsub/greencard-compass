// The Predictor: when may the cutoff pass a priority date? src/models/wait.py makes the
// forecast. The priority date stays in this page, so it is not in the address either.
import {$,fill,getJSON,group,option,writeAddress} from "./common.js";
import {BEHIND,drawDots,drawPath,drawRange} from "./pictures.js";
import {isDate,longMonth,monthNumber,shown,time} from "./format.js";

const DAY=86400000;
const TABLES=["FAD","DFF"];
const YEARS=[1,2,5];
const histories=new Map();
let index,forecast,pictures=[];  // pictures: functions that draw them again at another width

// --- The answer ---

const count=(number,word)=>`${number.toLocaleString("en-US")} ${word}${number===1?"":"s"}`;

/** Steps of 5%: the chances are not more exact than that */
function chance(share){
  const percent=Math.round(share*20)*5;
  return percent<5?"less than 5%":percent>95?"more than 95%":`about ${percent}%`;
}
/** How likely the cutoff of this category moves back within a year */
const risk=name=>forecast.back[name.slice(0,name.lastIndexOf("-"))];
/** The chance to be reached (one row of forecast.chances), the risk of moving back, and the usual error */
function facts(name,reached){
  const rows=[],off=forecast.cutoffs[name]?.off;
  if(reached)YEARS.forEach((years,i)=>rows.push([`Chance within ${count(years,"year")}`,chance(reached[i])]));
  rows.push(["Chance that the cutoff moves back within 1 year",chance(risk(name))]);
  if(off)rows.push(["How far off we were 1 year ahead, on average",count(Math.max(1,Math.round(off/30.44)),"month")]);
  return rows;
}

/**
 * For one table: the answer, why, where the cutoff is now, the facts, and what the pictures show:
 * range (months after the latest bulletin, null: more than 5 years), chances and back (the risk).
 */
function answer(name,date){
  const cutoff=index.now[name][0],latest=monthNumber(index.latest),month=longMonth(latest);
  if(cutoff==="C")return ["Now",`There is no cutoff in ${month}: everyone in this category can go ahead. A cutoff may come back later.`,""];
  if(!isDate(cutoff))return ["No forecast","No visas can be given for now, so there is no cutoff to start from.",""];

  const gap=Math.round((time(date)-time(cutoff))/DAY);
  if(!forecast.cutoffs[name]){
    return gap<0?["Now",`Your date is earlier than the cutoff in ${month}, ${shown(cutoff)}. The cutoff may move back later.`,""]
      :["No forecast","This cutoff is less than 3 years old. That is too short to learn from.",`The cutoff in ${month} is ${shown(cutoff)}.`];
  }
  if(gap<0)return ["Now",`Your date is earlier than the cutoff in ${month}, ${shown(cutoff)}. The cutoff may move back later.`,"",facts(name),{back:risk(name)}];
  const behind=gap?`${count(gap,"day")} before your date`:"the same day as yours. Your date must be earlier than the cutoff";
  let now=`The cutoff in ${month} is ${shown(cutoff)}, ${behind}.`;

  const {path,speed:[speed,since]}=forecast.cutoffs[name],start=longMonth(monthNumber(since)),pace=Math.round(speed);
  now+=speed<=0?` It has not moved forward since ${start}.`
    :` Since ${start} it moved forward ${pace?count(pace,"day"):"less than a day"} a month on average.`;

  const guess=path.findIndex(days=>days>gap),range=forecast.ranges[guess];
  if(!range)return ["Probably more than 5 years",`We expect that the cutoff needs more than ${path.length/12} years. That is too long `
    +`for a range. Of such dates in the past, ${Math.round(forecast.far*100)}% were reached within 5 years.`,now,facts(name),{range:[null,null,null],back:risk(name)}];
  const more=facts(name,forecast.chances[guess]),picture={range,chances:forecast.chances[guess],back:risk(name)};
  const [low,middle,high]=range.map(wait=>wait===null?null:longMonth(latest+wait));
  if(!low)return ["Probably more than 5 years","In the past, at least 9 in 10 similar waits took longer than that.",now,more,picture];
  const when=high===low?low:high?`${low} to ${high}`:`${low} or later`;
  const half=middle?`In the past, half of similar waits took ${count(range[1],"month")} or less, which would be ${middle}.`
    :"In the past, more than half of similar waits took over 5 years.";
  return [when,half+(high?" About 8 in 10 ended within this range.":middle?" At least 1 in 10 took over 5 years.":""),now,more,picture];
}

function fact([name,value]){
  const row=document.createElement("div");
  for(const [tag,text] of [["dt",name],["dd",value]])row.appendChild(document.createElement(tag)).textContent=text;
  return row;
}

// --- The pictures ---

function rowOfDots(words,share,kind=""){
  const row=document.createElement("div"),[name,box,value]=["span","span","span"].map(tag=>row.appendChild(document.createElement(tag)));
  row.className=`dots ${kind}`;
  name.textContent=words;value.textContent=chance(share);
  drawDots(box,share);
  return row;
}
function heading(text){
  const element=document.createElement("h3");
  element.textContent=text;
  return element;
}
function history(name){
  if(!histories.has(name))histories.set(name,getJSON(`../data/series/${name}.json`));
  return histories.get(name);
}

let asked=0,frame;
async function showPath(table,name,date,range,mine){
  const figure=$(`${table}-path`);
  try{
    const {first,values}=await history(name);
    if(mine!==asked)return;  // another choice was made meanwhile
    figure.hidden=false;
    const paint=()=>drawPath(figure.querySelector(".picture"),{first:monthNumber(first),values,date,range});
    const recent=values.slice(-BEHIND),notes=[range?.[0]
      ?"The line is the cutoff, and the bar shows when it may reach your date. On the way there will be stops and jumps."
      :range?"The line is the cutoff. It probably needs more than 5 years to reach your date."
      :"The line is the cutoff. Your turn has come, because it is above your date."];
    if(recent.includes("U"))notes.push("Gray: no visas could be given.");
    if(recent.includes("C"))notes.push("Pale blue: there was no cutoff.");
    figure.querySelector("figcaption").textContent=notes.join(" ");
    pictures.push(paint);
    paint();
  }catch{
    histories.delete(name);  // so that it can be tried again
    if(mine===asked)figure.hidden=true;  // the words and the table still say everything
  }
}
function showPictures(table,name,date,{range,chances,back}={}){
  const latest=monthNumber(index.latest),line=$(`${table}-range`),rows=$(`${table}-chances`);
  line.hidden=!range;
  if(range){
    const paint=()=>drawRange(line.querySelector(".picture"),latest,range);
    pictures.push(paint);
    paint();
  }
  rows.hidden=back===undefined;
  if(back!==undefined)rows.replaceChildren(
    ...chances?[heading("Chance that the cutoff passes your date within"),...YEARS.map((years,i)=>rowOfDots(count(years,"year"),chances[i]))]:[],
    heading("Chance that the cutoff moves back within"),rowOfDots("1 year",back,"back"));
  if(back===undefined||!isDate(index.now[name][0]))$(`${table}-path`).hidden=true;
  else showPath(table,name,date,range,asked);
}

function problem(input){
  const {validity,value}=input;
  if(validity.rangeOverflow)return "A priority date can't be in the future. Please check the year.";
  if(validity.rangeUnderflow)return "Please check the year of your priority date.";
  if(validity.badInput)return "This date doesn't exist. Please check it.";
  return value?"":"Enter your priority date to see the answer.";
}
function update(){
  const category=$("category").value,country=$("country").value;
  writeAddress({category,country});
  const wrong=problem($("date"));
  $("status").textContent=wrong;
  $("status").hidden=!wrong;
  $("result").hidden=Boolean(wrong);
  asked++;
  pictures=[];
  cancelAnimationFrame(frame);
  if(wrong)return;
  const shows=[];
  for(const table of TABLES){
    const name=`${table}-${category}-${country}`,date=$("date").value,[when,why,now,rows=[],picture]=answer(name,date);
    $(`${table}-answer`).textContent=when;
    $(`${table}-why`).textContent=why;
    $(`${table}-now`).textContent=now;
    $(`${table}-facts`).hidden=!rows.length;
    $(`${table}-facts`).replaceChildren(...rows.map(fact));
    shows.push(()=>showPictures(table,name,date,picture));
  }
  // Once for each new screen, and not for every step while a date is typed
  frame=requestAnimationFrame(()=>shows.forEach(show=>show()));
}

// --- The choices ---

/** Only what both tables have in the latest bulletin */
const has=(category,country)=>TABLES.every(table=>index.now[`${table}-${category}-${country}`]);

function fillChoices({category,country}){
  const countries=Object.keys(index.countries);
  const groups=["employment","family"].map(kind=>group(kind==="family"?"Family":"Employment",
    Object.entries(index.categories).filter(([code,about])=>about.kind===kind&&countries.some(c=>has(code,c)))
      .map(([code,{name}])=>option(code,name))));
  fill($("category"),groups,category,"EB2");
  fill($("country"),countries.filter(c=>has($("category").value,c)).map(c=>option(c,index.countries[c])),country,"ROW");
}
function showRecord(){
  const {inside,since,hopeful}=forecast,percent=table=>`${Math.round(inside[table]*100)}%`;
  const [given,real]=hopeful.map(share=>`${Math.round(share*100)}%`);
  $("record").textContent=`We tested such ranges on every month since ${longMonth(monthNumber(since))}, each time with only what `
    +`was known then. The real month was inside the range ${percent("FAD")} of the time for ${index.tables.FAD.name}, and `
    +`${percent("DFF")} for ${index.tables.DFF.name}.`;
  $("hopeful").textContent=`The chances within 5 years are the least certain. Where we gave a chance of 25% to 90%, the average was `
    +`${given}, and ${real} of those dates were really reached.`;
}
async function start(){
  try{
    [index,forecast]=await Promise.all(["index","forecast"].map(name=>getJSON(`../data/${name}.json`)));
    if(index.latest!==forecast.made)throw new Error("The forecast is for another month");
  }catch(error){
    console.error(error);
    $("status").textContent="The forecast could not be loaded. Please try again in a few minutes.";
    return;
  }
  const today=new Date();  // in the visitor's own time zone
  $("date").max=[today.getFullYear(),today.getMonth()+1,today.getDate()].map(n=>String(n).padStart(2,"0")).join("-");
  fillChoices({category:"EB2",country:"IND",...Object.fromEntries(new URLSearchParams(location.search))});
  showRecord();
  for(const id of ["choices","private","trust"])$(id).hidden=false;
  $("choices").addEventListener("change",()=>{
    fillChoices({category:$("category").value,country:$("country").value});
    update();
  });
  $("choices").addEventListener("submit",event=>event.preventDefault());
  let width;
  new ResizeObserver(([{contentRect}])=>{
    if(contentRect.width&&contentRect.width!==width)pictures.forEach(paint=>paint());
    width=contentRect.width;
  }).observe($("result"));
  update();
}
start();
