"use client";
import {useState} from "react";
const options=[["India","+91",10],["USA","+1",10],["UK","+44",10],["UAE","+971",9],["Qatar","+974",8],["Saudi","+966",9],["Singapore","+65",8],["Australia","+61",9],["Other","",15]];
export default function PhoneField(){
 const [i,set]=useState(0),[digits,change]=useState("");
 const [country,code,n]=options[i];
 return <div style={{minWidth:0}}>
 <span style={{display:"flex",gap:6,alignItems:"center"}}>
 <select aria-label="Country code" style={{width:"44%",minWidth:0,paddingInline:5}} value={i} onChange={e=>{set(+e.target.value);change("")}}>
 {options.map(([name,prefix],k)=><option key={name} value={k}>{name} {prefix}</option>)}
 </select>
 <input aria-label="Phone number" type="tel" autoComplete="tel-national" inputMode="tel" style={{flex:1,minWidth:0}} value={digits} required
 placeholder={code?n+" digits":"+country code"}
 pattern={!code?"[+][1-9][0-9]{7,14}":country==="India"?"[6-9][0-9]{9}":"[0-9]{"+n+"}"}
 title={code?"Enter "+n+" national digits without the country code":"Include + and country code"}
 onChange={e=>{let v=e.target.value.replace(/[ ()-]/g,"");if(code&&v.startsWith(code))v=v.slice(code.length);change(v)}}/>
 </span><input type="hidden" name="phone" value={code+digits}/>
 </div>
}
