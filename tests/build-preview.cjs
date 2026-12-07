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

const screens={};
for(const page of ['dashboard','chat','members','projects','events','rooms','support','network','profile','admin']){
 s.page=page;s.modal=null;render();screens[page]=root.innerHTML;
}
s.user=null;s.portalMode='login';render();screens.portal=root.innerHTML;
const css=fs.readFileSync(__dirname+'/../static/app.css','utf8');
const html=`<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>پیش‌نمایش خانه خلاق | Apple Glass</title><style>${css}</style><style>.preview-banner{position:fixed;left:15px;top:15px;z-index:90;background:#ffffffdc;border:1px solid white;color:#6268da;border-radius:20px;font:11px Tahoma;padding:10px 15px;box-shadow:0 10px 30px #6576ab25}.preview-banner button{border:0;background:#e6e8fa;color:#6b6ed0;padding:5px 12px;border-radius:10px;margin-right:8px}.preview-toast{position:fixed;bottom:15px;left:15px;background:#434b74;color:#fff;z-index:120;padding:11px 15px;border-radius:12px;display:none}</style></head><body><div class="ambient ambient-a"></div><div class="ambient ambient-b"></div><div class="ambient ambient-c"></div><div class="preview-banner">پیش‌نمایش UI با داده نمونه — بدون اتصال به سرور <button id="preview-portal">نمای پورتال</button><button id="preview-dash">داشبورد</button></div><div id="preview"></div><div id="preview-toast" class="preview-toast"></div><script>
const screens=${JSON.stringify(screens)};
function show(p){document.querySelector('#preview').innerHTML=screens[p]||screens.dashboard;window.scrollTo(0,0)}
show('dashboard');
document.addEventListener('click',e=>{const el=e.target.closest('button');if(!el)return;
 if(el.id==='preview-portal')return show('portal');if(el.id==='preview-dash')return show('dashboard');
 if(el.dataset.nav)return show(el.dataset.nav);
 if(el.dataset.chatChannel||el.dataset.chatPeer)return show('chat');
 const t=document.querySelector('#preview-toast');t.textContent='این صفحه برای بررسی ظاهر است؛ اجرای واقعی قابلیت‌ها داخل بسته سرور فعال است.';t.style.display='block';setTimeout(()=>t.style.display='none',3300);
});
</script></body></html>`;
fs.writeFileSync(__dirname+'/../preview.html',html);
console.log('preview generated',html.length);
