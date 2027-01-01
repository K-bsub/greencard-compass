// The history of one series: a step line for the cutoff, which holds for a whole month, and
// a strip under it for the months that were Current or Unavailable.
import {change,isDate,longMonth,monthStart,shortMonth,shown,time} from "./format.js";

const SVG="http://www.w3.org/2000/svg";
const MARGIN={top:12,right:14,bottom:28},STRIP=8,GAP=6;
const STEPS=[1,3,6,12,24,60,120];  // months between two labels of an axis

export function draw(parent,name,attributes={},text){
  const element=document.createElementNS(SVG,name);
  for(const [key,value] of Object.entries(attributes))element.setAttribute(key,value);
  if(text!==undefined)element.textContent=text;
  parent.append(element);
  return element;
}

/** Months to label between two months, at most `most` of them, on round years where possible */
export function ticks(first,last,most){
  const step=STEPS.find(s=>(last-first)/s<=most)??240;
  const months=[];
  for(let m=Math.ceil(first/step)*step;m<=last;m+=step)months.push(m);
  const years=step>=12;
  return {months,label:m=>years?String(Math.floor(m/12)):shortMonth(m),width:years?28:54};
}
export const monthOf=t=>{const d=new Date(t);return d.getUTCFullYear()*12+d.getUTCMonth()};

/** Neighboring months with the same letter, as [letter, first index, index after the last] */
export function letterRuns(values){
  const runs=[];
  values.forEach((value,i)=>{
    if(value!=="C"&&value!=="U")return;
    const last=runs.at(-1);
    if(last&&last[0]===value&&last[2]===i)last[2]=i+1;
    else runs.push([value,i,i+1]);
  });
  return runs;
}

/**
 * Draw into `box`, an element with position: relative.
 * first: the number of the first month. values: one for each month. before: the value of the
 * month before the first, if there is one. label: what the chart shows, for screen readers.
 */
export function drawChart(box,{first,values,before,label}){
  box.replaceChildren();
  const width=Math.max(280,box.clientWidth),dates=values.filter(isDate);
  const height=dates.length?Math.min(400,Math.max(260,width*0.45)):96;
  const bottom=height-MARGIN.bottom,stripTop=bottom-STRIP;
  const plotBottom=stripTop-GAP;

  let y=null,rows=null;
  if(dates.length){
    const times=dates.map(time),low=Math.min(...times),high=Math.max(...times);
    const room=Math.max((high-low)*0.06,45*86400000);
    y=t=>plotBottom-(plotBottom-MARGIN.top)*(t-low+room)/(high-low+2*room);
    rows=ticks(monthOf(low-room)+1,monthOf(high+room),height/52);
  }
  const left=rows?rows.width+12:10,right=width-MARGIN.right;
  const x=i=>left+(right-left)*i/values.length;
  const svg=draw(box,"svg",{viewBox:`0 0 ${width} ${height}`,width,height,class:"chart",tabindex:0,
    role:"slider","aria-label":label,"aria-valuemin":0,"aria-valuemax":values.length-1});

  // Months without a cutoff: a pale column, a strip, and the word where it fits
  for(const [letter,from,to] of letterRuns(values)){
    const kind=letter==="C"?"current":"unavailable",wide=Math.max(1.5,x(to)-x(from));
    draw(svg,"rect",{x:x(from),y:MARGIN.top,width:wide,height:plotBottom-MARGIN.top,class:`wash ${kind}`});
    draw(svg,"rect",{x:x(from),y:stripTop,width:wide,height:STRIP,class:`strip ${kind}`});
    if(wide>84)draw(svg,"text",{x:(x(from)+x(to))/2,y:(MARGIN.top+plotBottom)/2+4,class:"word"},shown(letter));
  }

  if(rows){
    for(const month of rows.months){
      const at=y(monthStart(month));
      draw(svg,"line",{x1:left,x2:right,y1:at,y2:at,class:"grid"});
      draw(svg,"text",{x:left-8,y:at+4,class:"tick y"},rows.label(month));
    }
    let path="",open=false;
    values.forEach((value,i)=>{
      if(!isDate(value)){open=false;return}
      const at=y(time(value)).toFixed(1);
      path+=open?`V${at}`:`M${x(i).toFixed(1)} ${at}`;
      path+=`H${x(i+1).toFixed(1)}`;
      open=true;
    });
    draw(svg,"path",{d:path,class:"line"});
    if(isDate(values.at(-1)))
      draw(svg,"circle",{cx:x(values.length-0.5),cy:y(time(values.at(-1))),r:4,class:"dot"});
  }

  const axis=ticks(first,first+values.length-1,(right-left)/70);
  draw(svg,"line",{x1:left,x2:right,y1:bottom,y2:bottom,class:"axis"});
  for(const month of axis.months){
    const at=x(month-first);
    draw(svg,"line",{x1:at,x2:at,y1:bottom,y2:bottom+4,class:"axis"});
    // The first and last labels stay inside the drawing
    if(at<=width-axis.width/2)draw(svg,"text",{x:Math.max(at,axis.width/2+2),y:bottom+18,class:"tick x"},axis.label(month));
  }

  // One month at a time, by pointer or arrow keys
  const cursor=draw(svg,"g",{class:"cursor",visibility:"hidden"});
  const hair=draw(cursor,"line",{y1:MARGIN.top,y2:bottom,class:"hair"});
  const point=draw(cursor,"circle",{r:4,class:"dot"});
  const tip=document.createElement("div");
  tip.className="tip";tip.hidden=true;
  const [value,month,moved]=["strong","span","span"].map(name=>tip.appendChild(document.createElement(name)));
  box.append(tip);
  let at=values.length-1;

  function select(i){
    at=Math.min(values.length-1,Math.max(0,i));
    const now=values[at],middle=x(at+0.5);
    value.textContent=shown(now);
    month.textContent=`${longMonth(first+at)} bulletin`;
    moved.textContent=change(at?values[at-1]:before,now);
    hair.setAttribute("x1",middle);hair.setAttribute("x2",middle);
    point.setAttribute("visibility",isDate(now)?"inherit":"hidden");
    if(isDate(now)){point.setAttribute("cx",middle);point.setAttribute("cy",y(time(now)))}
    svg.setAttribute("aria-valuenow",at);
    svg.setAttribute("aria-valuetext",[month,value,moved].map(e=>e.textContent).filter(Boolean).join(". "));
  }
  function show(){
    cursor.setAttribute("visibility","visible");
    tip.hidden=false;
    const middle=x(at+0.5),room=tip.offsetWidth+12;
    tip.style.left=`${middle+room<width?middle+12:Math.max(0,middle-room)}px`;
  }
  function hide(){cursor.setAttribute("visibility","hidden");tip.hidden=true}

  function follow(event){
    const from=svg.getBoundingClientRect();
    select(Math.floor(((event.clientX-from.left)*width/from.width-left)/(right-left)*values.length));
    show();
  }
  svg.addEventListener("pointerdown",follow);
  svg.addEventListener("pointermove",follow);
  // A finger leaves when it lifts. Then the month stays until something else is touched
  svg.addEventListener("pointerleave",event=>{if(event.pointerType!=="touch")hide()});
  svg.addEventListener("focus",()=>{if(svg.matches(":focus-visible"))show()});
  svg.addEventListener("blur",hide);
  svg.addEventListener("keydown",event=>{
    const to={ArrowLeft:at-1,ArrowDown:at-1,ArrowRight:at+1,ArrowUp:at+1,PageDown:at-12,PageUp:at+12,
      Home:0,End:values.length-1}[event.key];
    if(event.key==="Escape")hide();
    if(to===undefined)return;
    event.preventDefault();
    select(to);show();
  });
  select(at);
}
