"""Browser routing for a generated review link. Only the issuing loopback host opens editors."""
import hashlib
import hmac
import re
from urllib.parse import urlsplit

from .apps.presentation import page


TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def grant_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def owner_signature(key: str, token: str) -> str:
    return hmac.new(key.encode("ascii"), ("review-owner:" + token).encode("ascii"), hashlib.sha256).hexdigest()


def configured_origin(base_url: str) -> str:
    url = urlsplit(base_url)
    return url.scheme + "://" + url.netloc


def gateway(*, automatic: bool, direct: bool) -> bytes:
    # The fragment carries a file grant. The proxy never interprets the worktree path in the query.
    return page("查看差异", '<h1>查看差异</h1><p role="status">正在打开审阅链接…</p>'
                '<a id="web" hidden>在浏览器查看</a><noscript>请启用 JavaScript 打开审阅链接。</noscript>'
                '<script>const automatic=' + ('true' if automatic else 'false') + ';const direct='
                + ('true' if direct else 'false') + ';' + GATEWAY_SCRIPT + '</script>', label="文件对比", compact=True)


GATEWAY_SCRIPT = r"""
const match=/^#([A-Za-z0-9_-]{43})$/.exec(location.hash);
const web=document.getElementById("web"), status=document.querySelector('[role="status"]');
if (!match) {
    status.textContent="审阅链接不完整，请重新生成。";
} else {
    const token=match[1];
    const prefix=location.pathname.replace(/\/diff(?:\/html)?\/?$/,"");
    const html=prefix+"/smartkit/diff/"+token;
    web.href=html;
    let started=false;
    async function openReview() {
        if(started || document.prerendering || document.visibilityState!=="visible" || top!==self) return;
        started=true;
        if(direct || history.state?.attempted){ location.replace(html); return; }
        const controller=new AbortController();
        let timer;
        try {
            // Only a valid grant names a loopback port. An editable URL cannot select one.
            const info=await fetch(html+"/issuer",{credentials:"omit",cache:"no-store",redirect:"error"});
            if(!info.ok) throw new Error("Review unavailable");
            const issuer=await info.json();
            if(!Number.isInteger(issuer.port) || issuer.port<1 || issuer.port>65535) throw new Error("Invalid issuer");
            const local="http://127.0.0.1:"+issuer.port;
            timer=setTimeout(()=>controller.abort(),800);
            // The unverified loopback listener only receives the lookup digest, never the read capability.
            const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(token));
            const digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
            const response=await fetch(local+"/review-owner/"+digest,{
                signal:controller.signal,credentials:"omit",cache:"no-store",redirect:"error",referrerPolicy:"no-referrer"});
            const reply=response.ok ? await response.json() : null;
            if(reply && /^[a-f0-9]{64}$/.test(issuer.proof) && reply.proof===issuer.proof && /^[a-f0-9]{64}$/.test(reply.handoff)){
                history.replaceState({attempted:true},"");
                location.assign(local+"/review-local/"+digest+"/"+reply.handoff);
                return;
            }
        } catch (_) { /* Missing, unrelated or browser-blocked loopback uses the remote viewer. */ }
        finally { clearTimeout(timer); }
        history.replaceState({attempted:true},"");
        location.assign(html+"/open");
    }
    web.hidden=false;
    if(automatic || direct){
        document.addEventListener("visibilitychange",openReview);
        document.addEventListener("prerenderingchange",openReview);
        window.addEventListener("pageshow",e=>{if(e.persisted && history.state?.attempted) location.replace(html);});
        openReview();
    } else {
        status.textContent="请选择查看方式。";
        const open=document.createElement("button");
        open.textContent="打开差异"; open.onclick=openReview; web.before(open);
    }
}
"""
