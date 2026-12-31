// film4's pictures on a clock that follows the new voice
const F=require('./film4');const C=JSON.parse(require('fs').readFileSync(process.env.CLOCK));
const clock=t=>{const q=Math.max(0,Math.min(C.table.length-1.001,t/C.step)),i=Math.floor(q);return C.table[i]+(C.table[i+1]-C.table[i])*(q-i)};
module.exports={draw:(x,t)=>F.draw(x,Math.min(clock(t),F.END-.0001)),END:C.end,L:F.L};
