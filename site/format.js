// Months are counted from year 0, so consecutive bulletins differ by 1. Dates are in UTC
// everywhere, so that no visitor's time zone can move one to the day before.

export function monthNumber(text){  // "1991-10"
  const [year,month]=text.split("-").map(Number);
  return year*12+month-1;
}
const named=options=>new Intl.DateTimeFormat("en-US",{timeZone:"UTC",...options});
const LONG_MONTH=named({month:"long",year:"numeric"}),SHORT_MONTH=named({month:"short",year:"numeric"});
const SHORT_DATE=named({month:"short",day:"numeric",year:"numeric"});
const LONG_DATE=named({month:"long",day:"numeric",year:"numeric"});

export const monthStart=number=>Date.UTC(Math.floor(number/12),number%12,1);
export const longMonth=number=>LONG_MONTH.format(monthStart(number));
export const shortMonth=number=>SHORT_MONTH.format(monthStart(number));

export const isDate=value=>value!==null&&value.length>1;
export const time=value=>Date.parse(value);  // "2014-03-01" is read as UTC

/** A value of the data in words */
export function shown(value,format=LONG_DATE){
  if(value===null)return "No date available";
  if(value==="C")return "Current";
  if(value==="U")return "Unavailable";
  return format.format(time(value));
}
export const shownShort=value=>shown(value,SHORT_DATE);

/** What happened between two months, or "" where there is nothing to compare */
export function change(before,now){
  if(before===undefined||before===null||now===null)return "";
  if(before===now)return "No change";
  if(!isDate(now))return `Became ${shown(now)}`;
  if(!isDate(before))return `Was ${shown(before)}`;
  const days=Math.round((time(now)-time(before))/86400000);
  const size=`${Math.abs(days).toLocaleString("en-US")} ${Math.abs(days)===1?"day":"days"}`;
  return days>0?`Forward ${size}`:`Back ${size}`;
}
