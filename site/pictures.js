// The Predictor's pictures: the range on a timeline, the chances as dots, and the cutoff on its way
// to the priority date. predictor.js says the same in words, so each picture has a short label.
import {draw,letterRuns,monthOf,ticks} from "./chart.js";
import {isDate,longMonth,monthStart,shown,time} from "./format.js";

const AHEAD=60;  // months
export const BEHIND=120;
const DAY=86400000;

function canvas(box,height,label){
  const width=Math.max(240,box.clientWidth);
  box.replaceChildren();
  return [draw(box,"svg",{viewBox:`0 0 ${width} ${height}`,width,height,class:"chart",role:"img","aria-label":label}),width];
}
function years(svg,x,first,last,top,room,right){
  const axis=ticks(first,last,room/44);
  for(const month of axis.months){
    draw(svg,"line",{x1:x(month),x2:x(month),y1:top,y2:top+4,class:"axis"});
    if(x(month)+axis.width/2<=right)draw(svg,"text",{x:x(month),y:top+18,class:"tick x"},axis.label(month));
  }
}
/** A text in the middle of `at` that stays inside the drawing */
function place(svg,at,y,text,left,right){
  const element=draw(svg,"text",{x:at,y,class:"name"},text),half=element.getComputedTextLength()/2;
  element.setAttribute("x",Math.min(Math.max(at,left+half),right-half));
}

/** range: [low, middle, high] in months after `latest`. null: more than 5 years. */
export function drawRange(box,latest,[low,middle,high]){
  const label=!low?"Timeline of the next 5 years. The range starts after them."
    :`Timeline of the next 5 years. The range goes from ${longMonth(latest+low)} to ${high?longMonth(latest+high):"after them"}.`;
  const [svg,width]=canvas(box,76,label),left=16,right=width-22,top=24,tall=20;
  const x=months=>left+(right-left)*months/(AHEAD+1);
  draw(svg,"rect",{x:left,y:top,width:right-left,height:tall,rx:4,class:"track"});
  if(low){
    const end=high?x(high+1):right;
    draw(svg,"rect",{x:x(low),y:top,width:Math.max(4,end-x(low)),height:tall,rx:4,class:"range"});
    if(middle){
      const at=x(middle+0.5);
      // Too close to an end, the mark would cut the bar
      if(at-x(low)>5&&end-at>5)draw(svg,"rect",{x:at-1.5,y:top,width:3,height:tall,class:"middle"});
      place(svg,at,top-8,`half by ${longMonth(latest+middle)}`,left,right);
    }
  }else place(svg,(left+right)/2,top+15,"probably later than this",left,right);
  if(!high)draw(svg,"path",{d:`M${right+4} ${top+3}l9 ${tall/2-3}l-9 ${tall/2-3}z`,class:"range"});
  years(svg,month=>x(month-latest),latest,latest+AHEAD,top+tall+4,right-left,width);
}

/** How many of 10 dots to fill, in halves. Never all: nothing is certain. */
export const dots=share=>Math.min(9.5,Math.round(share*20)/2);

export function drawDots(box,share){
  const filled=dots(share),step=17,r=6.5;
  box.replaceChildren();
  const svg=draw(box,"svg",{viewBox:`0 0 ${10*step} 16`,width:10*step,"aria-hidden":"true"});
  for(let i=0;i<10;i++){
    const x=i*step+8;
    draw(svg,"circle",{cx:x,cy:8,r,class:filled-i>=1?"full":"empty"});
    if(filled-i===0.5)draw(svg,"path",{d:`M${x} ${8-r}A${r} ${r} 0 0 0 ${x} ${8+r}Z`,class:"full"});
  }
}

/** first, values: a whole series, as in data/series. range: as in drawRange, or null when the date is reached. */
export function drawPath(box,{first,values,date,range}){
  const latest=first+values.length-1,from=Math.max(first,latest-BEHIND+1),past=values.slice(from-first);
  const now=past.at(-1),low=range?.[0],high=range?.[2];
  const [svg,width]=canvas(box,Math.min(300,Math.max(220,box.clientWidth*0.5)),
    `The cutoff since ${longMonth(from)}. It is now ${shown(now)}, and your date is ${shown(date)}.`);
  const height=Number(svg.getAttribute("height")),top=30,bottom=height-28;
  const times=[...past.filter(isDate),date].map(time),least=Math.min(...times),most=Math.max(...times);
  const room=Math.max((most-least)*0.08,60*DAY);
  const y=t=>bottom-(bottom-top)*(t-least+room)/(most-least+2*room);
  const rows=ticks(monthOf(least-room)+1,monthOf(most+room),(bottom-top)/40);
  const left=rows.width+12,right=width-8,end=range?latest+AHEAD:latest;
  const x=month=>left+(right-left)*(month-from)/(end-from+1),today=x(latest+1);

  for(const [letter,start,stop] of letterRuns(past))
    draw(svg,"rect",{x:x(from+start),y:top,width:Math.max(1.5,x(from+stop)-x(from+start)),height:bottom-top,
      class:`wash ${letter==="C"?"current":"unavailable"}`});
  for(const month of rows.months){
    const at=y(monthStart(month));
    draw(svg,"line",{x1:left,x2:right,y1:at,y2:at,class:"grid"});
    draw(svg,"text",{x:left-8,y:at+4,class:"tick y"},rows.label(month));
  }
  draw(svg,"line",{x1:left,x2:right,y1:bottom,y2:bottom,class:"axis"});
  years(svg,x,from,end,bottom,right-left-30,width);

  const goal=y(time(date)),here=y(time(now));
  if(low){
    const stop=high?x(latest+high+1):right;
    // After 5 years the cutoff may still be where it is now
    draw(svg,"path",{d:`M${today} ${here}L${x(latest+low)} ${goal}H${stop}${high?"":`V${here}`}Z`,class:"fan"});
  }
  if(range){
    draw(svg,"line",{x1:today,x2:today,y1:top-20,y2:bottom,class:"axis"});
    place(svg,(today+right)/2,top-12,"Next 5 years",today,right);
  }
  place(svg,(left+today)/2,top-12,past.length===BEHIND?"Last 10 years":`Since ${longMonth(from)}`,left,today);
  let path="",open=false;
  past.forEach((value,i)=>{
    if(!isDate(value)){open=false;return}
    const at=y(time(value)).toFixed(1);
    path+=`${open?`V${at}`:`M${x(from+i).toFixed(1)} ${at}`}H${x(from+i+1).toFixed(1)}`;
    open=true;
  });
  draw(svg,"path",{d:path,class:"line"});
  draw(svg,"line",{x1:left,x2:right,y1:goal,y2:goal,class:"goal"});
  if(low)draw(svg,"rect",{x:x(latest+low),y:goal-4,width:Math.max(6,(high?x(latest+high+1):right)-x(latest+low)),height:8,rx:4,class:"range"});
  draw(svg,"circle",{cx:today,cy:here,r:4.5,class:"dot"});
  draw(svg,"text",{x:left+6,y:goal+(goal-8<top+6?18:-8),class:"name start"},"Your date");
}
