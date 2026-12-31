// What the Dates page and the Predictor share: loading data, and the lists of choices.

export const $=id=>document.getElementById(id);

export async function getJSON(url){
  const response=await fetch(url);
  if(!response.ok)throw new Error(`${url}: ${response.status}`);
  return response.json();
}

export function option(value,text){
  const element=document.createElement("option");
  element.value=value;element.textContent=text;
  return element;
}
export function group(label,options){
  const element=document.createElement("optgroup");
  element.label=label;
  element.append(...options);
  return element;
}
/** Offer only what the bulletin has had, and keep the choice when it is still there */
export function fill(select,content,wanted,otherwise){
  select.replaceChildren(...content);
  const values=[...select.options].map(o=>o.value);
  select.value=[wanted,otherwise].find(v=>values.includes(v))??values[0];
}

/** The address keeps these choices, so that they can be shared or saved */
export function writeAddress(choices){
  try{
    history.replaceState(null,"",`?${new URLSearchParams(choices)}`);
  }catch{}  // browsers refuse after many changes in a short time
}
