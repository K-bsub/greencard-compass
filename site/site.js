"use strict";

/** "1991-10" as "October 1991" */
function monthName(month){
  const [year,number]=month.split("-").map(Number);
  return new Date(year,number-1,1).toLocaleDateString("en-US",{month:"long",year:"numeric"});
}

async function getJSON(url){
  const response=await fetch(url);
  if(!response.ok)throw new Error(`${url}: ${response.status}`);
  return response.json();
}

async function showCoverage(){
  const status=document.getElementById("status");
  try{
    const index=await getJSON("data/index.json");
    document.getElementById("latest").textContent=monthName(index.latest);
    for(const [table,{first}] of Object.entries(index.tables))
      document.getElementById(`first-${table}`).textContent=`Since ${monthName(first)}`;
    document.getElementById("coverage").hidden=false;
    status.hidden=true;
  }catch(error){
    console.error(error);
    status.textContent="The dates could not be loaded. Please try again in a few minutes.";
  }
}

showCoverage();
