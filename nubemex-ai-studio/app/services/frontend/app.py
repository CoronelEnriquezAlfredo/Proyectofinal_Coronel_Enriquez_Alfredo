from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, time
from urllib.parse import urlparse
from telemetry import setup_logger, http_json

SERVICE_NAME = "frontend-service"
PORT = int(os.environ.get("PORT", "8080"))
AUTH_URL = os.environ.get("AUTH_SERVICE_URL", "http://auth-billing-service:8001")
AI_URL = os.environ.get("AI_SERVICE_URL", "http://ai-gateway-service:8002")
MAIL_URL = os.environ.get("MAIL_SERVICE_URL", "http://mail-service:8003")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b")

logger = setup_logger(SERVICE_NAME)
HTTP_COUNTS = {}
LATENCY_SUM = 0.0
LATENCY_CNT = 0

HTML_PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>NubeMex AI Studio</title>
<style>
  *{box-sizing:border-box}body{margin:0;font-family:'Segoe UI',system-ui,sans-serif;background:#0b0f19;color:#ececec}.hidden{display:none!important}button{cursor:pointer;font-family:inherit}
  .auth-bg{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px;background:radial-gradient(circle at 20% 20%,#1e1b4b 0%,#090d16 60%)}
  .auth-card{width:100%;max-width:440px;background:#111827;border:1px solid #263147;border-radius:18px;padding:28px}
  .brand-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px}.brand-head h1{margin:0;font-size:20px;font-weight:800;color:#fff}.brand-pill{background:#10a37f;color:#fff;font-size:11px;font-weight:700;padding:3px 10px;border-radius:999px}
  .auth-tabs{display:grid;grid-template-columns:1fr 1fr;gap:6px;background:#090d16;padding:4px;border-radius:11px;margin-bottom:18px}.auth-tab{text-align:center;padding:9px;border-radius:8px;font-size:13px;font-weight:700;color:#9ca3af;cursor:pointer}.auth-tab.active{background:#1f2937;color:#fff}
  .field-lbl{display:block;font-size:12px;color:#9ca3af;font-weight:600;margin-bottom:4px}.auth-inp{width:100%;padding:11px 13px;border-radius:10px;border:1px solid #374151;background:#090d16;color:#f9fafb;font-size:13.5px;margin-bottom:12px}
  .plan-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:4px 0 16px}.plan-opt{border:1px solid #374151;border-radius:10px;padding:10px 6px;text-align:center;background:#090d16;cursor:pointer}.plan-opt.active{border-color:#10a37f;background:rgba(16,163,127,0.14)}.plan-opt strong{display:block;font-size:13px;color:#fff}.plan-opt small{font-size:11px;color:#9ca3af}
  .btn-primary{width:100%;padding:11px;border:none;border-radius:10px;background:#10a37f;color:#fff;font-weight:700;font-size:14px}
  .hub-bg{min-height:100vh;padding:32px 20px;background:radial-gradient(circle at 80% 10%,#172554 0%,#090d16 55%)}.hub-container{max-width:960px;margin:0 auto}
  .hub-top{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;background:#111827;border:1px solid #263147;border-radius:14px;padding:14px 20px;margin-bottom:24px}
  .hub-cards{display:grid;grid-template-columns:1fr 1fr;gap:20px}@media(max-width:760px){.hub-cards{grid-template-columns:1fr}}
  .hub-tile{background:#111827;border:1px solid #263147;border-radius:18px;padding:28px;cursor:pointer}.hub-tile:hover{border-color:#38bdf8}.hub-tile h2{margin:10px 0 8px;font-size:20px}.hub-tile p{margin:0 0 18px;color:#9ca3af;font-size:14px;line-height:1.5}
  .plan-bar{margin-top:22px;background:#111827;border:1px solid #263147;border-radius:14px;padding:16px 20px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
  .mini-btn{padding:8px 13px;border-radius:9px;border:1px solid #374151;background:#1f2937;color:#f3f4f6;font-size:12.5px;font-weight:600}.mini-btn.green{background:#10a37f;border-color:#10a37f;color:#fff}
  .gpt-layout{display:flex;height:100vh;width:100vw;overflow:hidden;background:#212121;color:#ececec}.gpt-sidebar{width:265px;background:#171717;display:flex;flex-direction:column;padding:12px;border-right:1px solid #2a2a2a;flex-shrink:0}
  .gpt-new-btn{display:flex;align-items:center;justify-content:space-between;width:100%;padding:10px 12px;border-radius:10px;border:1px solid #333;background:transparent;color:#ececec;font-size:13.5px;font-weight:600;margin-bottom:14px}
  .gpt-history{flex:1;overflow-y:auto}.gpt-chat-item{padding:9px 11px;border-radius:8px;font-size:13px;color:#d1d5db;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-bottom:2px}.gpt-chat-item.active,.gpt-chat-item:hover{background:#262626;color:#fff}
  .gpt-side-foot{border-top:1px solid #2a2a2a;padding-top:10px;display:flex;flex-direction:column;gap:6px}.gpt-main{flex:1;display:flex;flex-direction:column;height:100vh;position:relative}
  .gpt-topbar{height:54px;padding:0 20px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #2c2c2c}.gpt-tools{display:flex;gap:6px;flex-wrap:wrap}
  .gpt-tool-chip{padding:5px 11px;border-radius:999px;font-size:12px;border:1px solid #3a3a3a;background:#2a2a2a;color:#d1d5db;cursor:pointer}.gpt-tool-chip.active{background:#10a37f;border-color:#10a37f;color:#fff;font-weight:600}
  .gpt-scroll{flex:1;overflow-y:auto;padding:24px 16px 140px}.gpt-thread{max-width:760px;margin:0 auto}
  .gpt-row-user{display:flex;justify-content:flex-end;margin-bottom:20px}.gpt-bubble-user{background:#2f2f2f;color:#ececec;padding:12px 16px;border-radius:18px;max-width:78%;font-size:14.5px;white-space:pre-wrap}
  .gpt-row-ai{display:flex;gap:14px;align-items:flex-start;margin-bottom:22px}.gpt-avatar{width:30px;height:30px;border-radius:50%;background:#10a37f;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:13px;flex-shrink:0}.gpt-text-ai{flex:1;font-size:14.5px;line-height:1.65;white-space:pre-wrap}
  .gpt-composer-wrap{position:absolute;bottom:0;left:0;right:0;background:linear-gradient(transparent,#212121 28%);padding:14px 16px 18px}.gpt-composer{max-width:760px;margin:0 auto;background:#2f2f2f;border:1px solid #424242;border-radius:24px;padding:8px 12px 8px 18px;display:flex;align-items:center;gap:10px}
  .gpt-composer input{flex:1;background:transparent;border:none;color:#fff;font-size:14.5px;outline:none}.gpt-send-btn{width:34px;height:34px;border-radius:50%;border:none;background:#fff;color:#000;font-weight:900;font-size:16px}
  .gm-layout{display:flex;flex-direction:column;height:100vh;width:100vw;background:#f6f8fc;color:#202124;overflow:hidden}.gm-header{height:64px;padding:8px 18px;display:flex;align-items:center;justify-content:space-between;background:#f6f8fc;border-bottom:1px solid #e0e4ec;gap:16px}
  .gm-brand{display:flex;align-items:center;gap:10px}.gm-logo-box{width:34px;height:34px;border-radius:8px;background:linear-gradient(135deg,#ea4335,#fbbc05);color:#fff;font-weight:900;display:flex;align-items:center;justify-content:center;font-size:18px}
  .gm-search{flex:1;max-width:680px;background:#eaf1fb;border-radius:24px;padding:0 16px;height:44px;display:flex;align-items:center;gap:10px}.gm-search input{flex:1;border:none;background:transparent;outline:none;font-size:14.5px;color:#202124}
  .gm-nav-btn{padding:7px 13px;border-radius:18px;border:1px solid #dadce0;background:#fff;color:#3c4043;font-size:12.5px;font-weight:600}.gm-body{flex:1;display:flex;overflow:hidden}.gm-sidebar{width:240px;padding:12px;display:flex;flex-direction:column}
  .gm-compose-btn{background:#c2e7ff;color:#001d35;border:none;border-radius:16px;padding:14px 20px;font-size:14px;font-weight:600;margin-bottom:14px;width:fit-content}.gm-folder{display:flex;justify-content:space-between;padding:9px 16px;border-radius:0 20px 20px 0;font-size:13.5px;cursor:pointer}.gm-folder.active{background:#d3e3fd;font-weight:700}
  .gm-main-pane{flex:1;background:#fff;border-radius:16px;margin:0 16px 16px 0;border:1px solid #e0e4ec;display:flex;flex-direction:column;overflow:hidden}.gm-list{flex:1;overflow-y:auto}.gm-row{display:grid;grid-template-columns:210px 1fr 110px;align-items:center;gap:12px;padding:11px 18px;border-bottom:1px solid #f1f3f4;cursor:pointer;font-size:13.5px}.gm-row:hover{background:#f8fafd}
  .gm-compose-modal{position:fixed;bottom:0;right:28px;width:450px;max-width:calc(100vw - 32px);background:#fff;border-radius:12px 12px 0 0;box-shadow:0 8px 30px rgba(0,0,0,0.28);border:1px solid #dadce0;z-index:50;display:flex;flex-direction:column}
  .gm-modal-head{background:#f2f6fc;padding:10px 16px;border-radius:12px 12px 0 0;display:flex;justify-content:space-between;font-weight:700;color:#041e49}.gm-modal-inp,.gm-modal-txt{border:none;border-bottom:1px solid #f1f3f4;padding:10px 16px;font-size:13.5px;outline:none;color:#202124;font-family:inherit}.gm-modal-txt{height:180px;resize:none}
  .gm-send-btn{background:#0b57d0;color:#fff;border:none;border-radius:18px;padding:9px 22px;font-weight:600;margin:10px 16px;width:fit-content}.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#323232;color:#fff;padding:10px 18px;border-radius:8px;font-size:13px;z-index:99}
</style>
</head>
<body>
<div id="toast" class="toast hidden"></div>
<div id="view-auth" class="auth-bg"><div class="auth-card"><div class="brand-head"><h1>NubeMex AI Studio</h1><span class="brand-pill">4 Microservicios</span></div><div class="auth-tabs"><div class="auth-tab active" id="tabLogin" onclick="switchAuth('login')">Iniciar Sesion</div><div class="auth-tab" id="tabReg" onclick="switchAuth('register')">Crear Cuenta</div></div><div id="formLogin"><label class="field-lbl">Correo</label><input id="loginEmail" class="auth-inp" type="email"/><label class="field-lbl">Contrasena</label><input id="loginPass" class="auth-inp" type="password"/><button class="btn-primary" onclick="doLogin()">Continuar</button></div><div id="formRegister" class="hidden"><label class="field-lbl">Nombre</label><input id="regName" class="auth-inp" type="text"/><label class="field-lbl">Correo</label><input id="regEmail" class="auth-inp" type="email"/><label class="field-lbl">Empresa</label><input id="regCompany" class="auth-inp" type="text"/><label class="field-lbl">Contrasena</label><input id="regPass" class="auth-inp" type="password"/><label class="field-lbl">Plan</label><div class="plan-grid"><div class="plan-opt active" data-plan="Starter" onclick="selectPlan(this)"><strong>Starter</strong><small>5 cred</small></div><div class="plan-opt" data-plan="Pro" onclick="selectPlan(this)"><strong>Pro</strong><small>15 cred</small></div><div class="plan-opt" data-plan="Enterprise" onclick="selectPlan(this)"><strong>Enterprise</strong><small>50 cred</small></div></div><button class="btn-primary" onclick="doRegister()">Crear Cuenta</button></div></div></div>
<div id="view-hub" class="hub-bg hidden"><div class="hub-container"><div class="hub-top"><div><strong id="hubWelcome">Hola</strong><div style="font-size:12.5px;color:#9ca3af;" id="hubSub">-</div></div><div style="display:flex;gap:8px;align-items:center;"><span style="background:#1f2937;padding:6px 12px;border-radius:999px;font-size:12px;">Plan: <strong id="hubPlan">-</strong></span><span style="background:#1f2937;padding:6px 12px;border-radius:999px;font-size:12px;">Creditos: <strong id="hubCredits">0</strong></span><button class="mini-btn" onclick="logout()">Salir</button></div></div><div class="hub-cards"><div class="hub-tile" onclick="openGPT()"><h2>NubeMex GPT (Ollama)</h2><p>Chat estilo ChatGPT con validacion por plan y guardado por correo.</p><button class="btn-primary" style="width:auto;">Abrir Chat IA</button></div><div class="hub-tile" onclick="openGmail()"><h2>NubeMex Mail (Interno)</h2><p>Buzon estilo Gmail con recibidos, enviados y redaccion.</p><button class="mini-btn">Abrir Correo</button></div></div><div class="plan-bar"><span style="font-size:13px;color:#9ca3af;">Cambiar plan:</span><div style="display:flex;gap:8px;"><button class="mini-btn" onclick="upgradePlan('Starter')">Starter (5)</button><button class="mini-btn" onclick="upgradePlan('Pro')">Pro (15)</button><button class="mini-btn green" onclick="upgradePlan('Enterprise')">Enterprise (50)</button></div></div></div></div>
<div id="view-gpt" class="gpt-layout hidden"><aside class="gpt-sidebar"><button class="gpt-new-btn" onclick="newGPTSession()"><span>+ Nuevo chat</span></button><div class="gpt-history" id="gptSessionList"></div><div class="gpt-side-foot"><button class="gpt-new-btn" style="margin:0;" onclick="openGmail()">Ir a NubeMex Mail</button><button class="gpt-new-btn" style="margin:0;" onclick="showView('hub')">Inicio</button></div></aside><main class="gpt-main"><div class="gpt-topbar"><div>NubeMex GPT (<strong id="gptTopCredits">0</strong> cred)</div><div class="gpt-tools"><div class="gpt-tool-chip active" data-tool="chat" onclick="setGPTTool(this)">Chat</div><div class="gpt-tool-chip" data-tool="email_gen" onclick="setGPTTool(this)">Redactor Correo</div><div class="gpt-tool-chip" data-tool="exec_summary" onclick="setGPTTool(this)">Resumen BI</div><button class="mini-btn" onclick="showView('hub')">Inicio</button></div></div><div class="gpt-scroll" id="gptScrollArea"><div class="gpt-thread" id="gptThread"></div></div><div class="gpt-composer-wrap"><form class="gpt-composer" onsubmit="sendGPTMessage(event)"><input id="gptInput" type="text" placeholder="Escribe un mensaje..." required/><button type="submit" class="gpt-send-btn">&uarr;</button></form></div></main></div>
<div id="view-gmail" class="gm-layout hidden"><header class="gm-header"><div class="gm-brand"><div class="gm-logo-box">M</div><strong>NubeMex Mail</strong></div><div class="gm-search"><input id="gmSearchInput" type="text" placeholder="Buscar correo..." oninput="renderGmailList()"/></div><div style="display:flex;gap:8px;"><button class="gm-nav-btn" onclick="openGPT()">Chat IA</button><button class="gm-nav-btn" onclick="showView('hub')">Inicio</button></div></header><div class="gm-body"><aside class="gm-sidebar"><button class="gm-compose-btn" onclick="openComposeModal()">Redactar</button><div class="gm-folder active" id="fld-inbox" onclick="setGmailFolder('inbox')"><span>Recibidos</span><span id="cnt-inbox">0</span></div><div class="gm-folder" id="fld-sent" onclick="setGmailFolder('sent')"><span>Enviados</span><span id="cnt-sent">0</span></div></aside><section class="gm-main-pane"><div class="gm-list" id="gmListView"></div></section></div><div id="gmComposeModal" class="gm-compose-modal hidden"><div class="gm-modal-head"><span>Mensaje nuevo</span><span style="cursor:pointer;" onclick="closeComposeModal()">&times;</span></div><input id="gmTo" class="gm-modal-inp" type="email" placeholder="Para"/><input id="gmSubj" class="gm-modal-inp" type="text" placeholder="Asunto"/><textarea id="gmBody" class="gm-modal-txt" placeholder="Mensaje..."></textarea><button class="gm-send-btn" onclick="sendGmail()">Enviar</button></div></div>
<script>
let currentUser=null,regPlan='Starter',activeTool='chat',currentSessionId='ses_'+Date.now(),currentSessionTitle='Nuevo chat',allMessages=[],gmailData={inbox:[],sent:[]},gmailFolder='inbox';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function showToast(msg){const t=document.getElementById('toast');t.textContent=msg;t.classList.remove('hidden');setTimeout(()=>t.classList.add('hidden'),4000)}
function showView(v){['auth','hub','gpt','gmail'].forEach(id=>document.getElementById('view-'+id).classList.add('hidden'));document.getElementById('view-'+v).classList.remove('hidden')}
function syncUserHeaders(){if(!currentUser)return;document.getElementById('hubWelcome').textContent='Hola, '+currentUser.full_name;document.getElementById('hubSub').textContent=currentUser.email+' ? '+currentUser.company;document.getElementById('hubPlan').textContent=currentUser.plan;document.getElementById('hubCredits').textContent=currentUser.credits;document.getElementById('gptTopCredits').textContent=currentUser.credits}
function switchAuth(m){document.getElementById('tabLogin').classList.toggle('active',m==='login');document.getElementById('tabReg').classList.toggle('active',m==='register');document.getElementById('formLogin').classList.toggle('hidden',m!=='login');document.getElementById('formRegister').classList.toggle('hidden',m!=='register')}
function selectPlan(el){document.querySelectorAll('.plan-opt').forEach(x=>x.classList.remove('active'));el.classList.add('active');regPlan=el.dataset.plan}
async function doRegister(){const r=await fetch('/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({full_name:document.getElementById('regName').value.trim(),email:document.getElementById('regEmail').value.trim(),company:document.getElementById('regCompany').value.trim(),password:document.getElementById('regPass').value,plan:regPlan})});const o=await r.json();if(!r.ok){showToast(o.error);return}currentUser=o.user;syncUserHeaders();showView('hub')}
async function doLogin(){const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:document.getElementById('loginEmail').value.trim(),password:document.getElementById('loginPass').value})});const o=await r.json();if(!r.ok){showToast(o.error);return}currentUser=o.user;syncUserHeaders();showView('hub')}
function logout(){currentUser=null;showView('auth')}
async function upgradePlan(p){const r=await fetch('/api/plan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:currentUser.email,plan:p})});const o=await r.json();if(r.ok){currentUser=o.user;syncUserHeaders();showToast('Plan: '+p)}}
async function openGPT(){showView('gpt');await fetchGPTData(true)}
function newGPTSession(){currentSessionId='ses_'+Date.now();currentSessionTitle='Nuevo chat';renderGPTSidebar();renderGPTThread()}
function selectGPTSession(s,t){currentSessionId=s;currentSessionTitle=t;renderGPTSidebar();renderGPTThread()}
function setGPTTool(el){document.querySelectorAll('.gpt-tool-chip').forEach(x=>x.classList.remove('active'));el.classList.add('active');activeTool=el.dataset.tool}
async function fetchGPTData(pick=false){const r=await fetch('/api/ai/history?email='+encodeURIComponent(currentUser.email));const o=await r.json();if(o.user){currentUser=o.user;syncUserHeaders()}allMessages=o.messages||[];if(pick&&allMessages.length){const l=allMessages[allMessages.length-1];currentSessionId=l.session_id;currentSessionTitle=l.session_title}renderGPTSidebar();renderGPTThread()}
function renderGPTSidebar(){const map=new Map();allMessages.forEach(m=>{if(!map.has(m.session_id))map.set(m.session_id,m.session_title)});if(!map.has(currentSessionId))map.set(currentSessionId,currentSessionTitle);document.getElementById('gptSessionList').innerHTML=Array.from(map.entries()).reverse().map(([s,t])=>`<div class="gpt-chat-item ${s===currentSessionId?'active':''}" onclick="selectGPTSession('${esc(s)}','${esc(t)}')">${esc(t)}</div>`).join('')}
function renderGPTThread(){const msgs=allMessages.filter(m=>m.session_id===currentSessionId);document.getElementById('gptThread').innerHTML=msgs.map(m=>m.role==='user'?`<div class="gpt-row-user"><div class="gpt-bubble-user">${esc(m.content)}</div></div>`:`<div class="gpt-row-ai"><div class="gpt-avatar">AI</div><div class="gpt-text-ai">${esc(m.content)}</div></div>`).join('')||'<div style="text-align:center;color:#9ca3af;margin-top:15vh;">Envia un mensaje para iniciar.</div>';document.getElementById('gptScrollArea').scrollTop=1e9}
async function sendGPTMessage(e){e.preventDefault();const inp=document.getElementById('gptInput');const prompt=inp.value.trim();if(!prompt)return;if(currentSessionTitle==='Nuevo chat')currentSessionTitle=prompt.slice(0,32);inp.value='';allMessages.push({session_id:currentSessionId,session_title:currentSessionTitle,tool:activeTool,role:'user',content:prompt});renderGPTSidebar();renderGPTThread();const r=await fetch('/api/ai/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:currentUser.email,session_id:currentSessionId,session_title:currentSessionTitle,tool:activeTool,prompt})});const o=await r.json();if(!r.ok){allMessages.pop();renderGPTThread();showToast(o.error);return}currentUser=o.user;syncUserHeaders();await fetchGPTData(false)}
async function openGmail(){showView('gmail');await loadGmailData()}
async function loadGmailData(){const r=await fetch('/api/mail/inbox?email='+encodeURIComponent(currentUser.email));gmailData=await r.json();document.getElementById('cnt-inbox').textContent=gmailData.inbox.length;document.getElementById('cnt-sent').textContent=gmailData.sent.length;renderGmailList()}
function setGmailFolder(f){gmailFolder=f;document.getElementById('fld-inbox').classList.toggle('active',f==='inbox');document.getElementById('fld-sent').classList.toggle('active',f==='sent');renderGmailList()}
function renderGmailList(){const q=(document.getElementById('gmSearchInput').value||'').toLowerCase();const list=(gmailFolder==='sent'?gmailData.sent:gmailData.inbox).filter(m=>(m.subject||'').toLowerCase().includes(q)||(m.body||'').toLowerCase().includes(q)||(m.sender_email||'').toLowerCase().includes(q));document.getElementById('gmListView').innerHTML=list.map(m=>`<div class="gm-row"><div><strong>${esc(m.sender_email)}</strong></div><div><strong>${esc(m.subject)}</strong> ? ${esc((m.body||'').slice(0,70))}</div><div style="text-align:right;color:#5f6368;">${esc(m.created_at)}</div></div>`).join('')||'<div style="padding:30px;color:#5f6368;">Sin correos.</div>'}
function openComposeModal(){document.getElementById('gmComposeModal').classList.remove('hidden')}
function closeComposeModal(){document.getElementById('gmComposeModal').classList.add('hidden')}
async function sendGmail(){const r=await fetch('/api/mail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sender:currentUser.email,recipient:document.getElementById('gmTo').value.trim(),subject:document.getElementById('gmSubj').value.trim(),body:document.getElementById('gmBody').value.trim()})});const o=await r.json();if(!r.ok){showToast(o.error);return}closeComposeModal();showToast('Correo enviado');await loadGmailData()}
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict):
        raw = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _record(self, path: str, code: int, elapsed: float):
        global LATENCY_SUM, LATENCY_CNT
        HTTP_COUNTS[(path, code)] = HTTP_COUNTS.get((path, code), 0) + 1
        LATENCY_SUM += elapsed
        LATENCY_CNT += 1

    def do_GET(self):
        t0 = time.time()
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"status": "ok", "service": SERVICE_NAME})
            self._record("/health", 200, time.time() - t0)
            return
        if parsed.path == "/metrics":
            lines = ["# HELP http_requests_total Total HTTP requests", "# TYPE http_requests_total counter"]
            for (p, c), v in HTTP_COUNTS.items():
                lines.append(f'http_requests_total{{service="{SERVICE_NAME}",path="{p}",status="{c}"}} {v}')
            lines += [
                "# HELP http_request_duration_seconds_sum Total duration",
                "# TYPE http_request_duration_seconds_sum counter",
                f'http_request_duration_seconds_sum{{service="{SERVICE_NAME}"}} {LATENCY_SUM:.6f}',
                "# HELP http_request_duration_seconds_count Total count",
                "# TYPE http_request_duration_seconds_count counter",
                f'http_request_duration_seconds_count{{service="{SERVICE_NAME}"}} {LATENCY_CNT}',
            ]
            raw = ("\n".join(lines) + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/api/ai/history":
            st, out = http_json("GET", f"{AI_URL}/history?{parsed.query}", timeout=10)
            self._send_json(st, out)
            self._record(parsed.path, st, time.time() - t0)
            return
        if parsed.path == "/api/mail/inbox":
            st, out = http_json("GET", f"{MAIL_URL}/inbox?{parsed.query}", timeout=10)
            self._send_json(st, out)
            self._record(parsed.path, st, time.time() - t0)
            return
        raw = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
        self._record("/", 200, time.time() - t0)

    def do_POST(self):
        t0 = time.time()
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        route_map = {
            "/api/register": f"{AUTH_URL}/register",
            "/api/login": f"{AUTH_URL}/login",
            "/api/plan": f"{AUTH_URL}/plan",
            "/api/ai/chat": f"{AI_URL}/chat",
            "/api/mail/send": f"{MAIL_URL}/send",
        }
        target = route_map.get(path)
        if not target:
            self._send_json(404, {"error": "Not found"})
            self._record(path, 404, time.time() - t0)
            return
        try:
            st, out = http_json("POST", target, body, timeout=180)
            self._send_json(st, out)
            self._record(path, st, time.time() - t0)
        except Exception as exc:
            logger.error(f"Error proxy {path}: {exc}")
            self._send_json(502, {"error": str(exc)})
            self._record(path, 502, time.time() - t0)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    logger.info(f"{SERVICE_NAME} escuchando en puerto {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
