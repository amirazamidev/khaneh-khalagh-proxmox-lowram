const fs=require('fs'), vm=require('vm'), assert=require('assert');
let code=fs.readFileSync(__dirname+'/../static/app.js','utf8').replace(/\nboot\(\);\n/,'\n');
code+='\n;globalThis.testHooks={s,render,renderModal,renderPortal};';
const root={innerHTML:''},ctx={document:{querySelector:()=>root,addEventListener:()=>{}},window:{scrollTo:()=>{}},setInterval:()=>{},setTimeout:()=>{},clearTimeout:()=>{},navigator:{clipboard:{writeText:async()=>{}}},console,Intl,Date,Number,Array,String,confirm:()=>true};ctx.globalThis=ctx;
vm.createContext(ctx);
vm.runInContext(code,ctx);
const {s,render}=ctx.testHooks;
render();assert(root.innerHTML.includes('خانه خلاق'));
s.user={id:1,name:'کاربر آزمایشی',phone:'09120000000',role:'admin',status:'approved',bio:'سلام',skills:'طراحی، فناوری'};
s.data={overview:{stats:{members:10,events:2,channels:5,my_bookings:2},announcements:[{title:'عنوان',body:'بدنه'}],internet:{eligible:true}}, channels:{channels:[{id:1,title:'عمومی',description:'توضیح'}]},members:{members:[{id:2,name:'عضو نمونه',role:'member',skills:'طراحی',bio:'سلام',status:'approved'}]},messages:{messages:[{id:1,author_id:2,author_name:'عضو نمونه',body:'درود',created_at:'2026-12-01 12:00'}]},projects:{projects:[{id:1,title:'همکاری',description:'فرصت همکاری در تیم',tags:'طراحی',author_id:2,author_name:'عضو نمونه'}]},events:{events:[{id:1,title:'کارگاه آموزشی',starts_at:'2027-01-21 16:00',capacity:30,registered:2,joined:0,type:'کارگاه',description:'توضیح',theme:'lilac'}]},rooms:{rooms:[{id:1,name:'اتاق جلسه',capacity:8,description:'اتاق',theme:'sky'}]},bookings:{bookings:[]},tickets:{tickets:[]},network:{eligible:true,configured:false,has_credentials:false,note:'لینک نیازمند تنظیم'},admin:{stats:{approved:5,pending:1,tickets:1,bookings:2},users:[{id:2,name:'عضو نمونه',phone:'09120000002',role:'member',status:'pending',internet_allowed:0}],tickets:[]}};
for(const page of ['dashboard','chat','members','projects','events','rooms','support','network','profile','admin']){
 s.page=page;render();assert(root.innerHTML.length>1000,page);assert(root.innerHTML.includes('خانه خلاق'),page);assert(!root.innerHTML.includes('>undefined<'),page);console.log(page,'OK',root.innerHTML.length);
}
s.modal={type:'adminEvent'};render();assert(root.innerHTML.includes('adminEventForm'));console.log('modal OK');
