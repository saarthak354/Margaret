"""Real Chromium + local Margaret. Run separately with Playwright and models installed."""

import base64
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
AUDIO = Path(__file__).parent / "audio"

# Only replace the input device. Native Web Audio, recorder, fetch, and speech
# processing run normally. Tap the outgoing Web Audio graph to measure onset.
PROBE = """
window.audit = {previews:[], responses:[], tracks:[], uploads:[], parts:[], starts:[], leaks:[], audible:[], ends:[]};
const realFetch = window.fetch;
window.micOn = () => audit.tracks.some(t=>t.readyState==='live' && t.enabled);
const check = label => { if(micOn()) audit.leaks.push(label) };
window.fetch = async function(url, opts) {
  if (url.endsWith('/turn')) {
    check('upload'); audit.uploads.push(performance.now());
  }
  if (url.includes('/voice/')) {
    check('prefetch'); audit.parts.push([url,performance.now()]);
  }
  const response=await realFetch.call(window,url,opts);
  if(url.endsWith('/partial')){
    const at=performance.now();
    const result=await response.clone().json();
    if(result.text) audit.previews.push({text:result.text,at,end:audit.speechEnd,uploads:audit.uploads.length});
  }
  if(url.includes('/voice/')) audit.responses.push(performance.now());
  return response;
};
const connect = AudioBufferSourceNode.prototype.connect;
const meters = new Map();
AudioBufferSourceNode.prototype.connect = function(to,...args) {
  const result = connect.call(this,to,...args);
  if(to !== this.context.destination) return result;
  check('play');
  audit.starts.push(performance.now());
  const meter = this.context.createAnalyser();
  meter.fftSize=1024;
  connect.call(this,meter);
  const samples = new Float32Array(meter.fftSize);
  const poll=setInterval(()=>{
    check('during playback');
    if(meters.get(meter)) return;
    meter.getFloatTimeDomainData(samples);
    if(samples.some(x=>Math.abs(x)>0.005)){
        audit.audible.push(performance.now()); meters.set(meter,true);
    }
  },5);
  this.addEventListener('ended',()=>{
    clearInterval(poll);meters.delete(meter); audit.ends.push(performance.now());
  });
  return result;
};
navigator.mediaDevices.getUserMedia = async () => {
  const ctx = new AudioContext();
  await ctx.resume();
  const dest = ctx.createMediaStreamDestination();
  window.feed = async data=>{
    const src=ctx.createBufferSource();
    const decoded=await ctx.decodeAudioData(Uint8Array.from(atob(data),c=>c.charCodeAt(0)).buffer);
    const pcm=decoded.getChannelData(0);
    let last=pcm.length-1;
    while(last>0 && Math.abs(pcm[last])<0.005) last--;
    src.buffer=decoded;
    src.connect(dest);
    const start=ctx.currentTime+0.12;
    audit.speechEnd=performance.now()+120+1000*last/decoded.sampleRate;
    src.start(start);
  };
  audit.tracks.push(...dest.stream.getTracks());
  return dest.stream;
};
"""


def run(page):
    page.set_default_timeout(18000)
    page.add_init_script(PROBE)
    problems = []
    page.on("pageerror", lambda exc: problems.append(str(exc)))

    def fresh():
        page.goto(URL)
        page.wait_for_selector(".turn")

    def listen():
        page.wait_for_function(
            "micOn() && document.querySelector('#status').textContent.startsWith('Listening')"
        )

    def released():
        assert page.evaluate(
            "audit.tracks.length>0 && audit.tracks.every(t=>t.readyState==='ended')"
        )

    def turn(n, manual=False):
        count = page.evaluate("audit.audible.length")
        uploads = page.evaluate("audit.uploads.length")
        data = base64.b64encode((AUDIO / f"turn{n}.ogg").read_bytes()).decode()
        page.evaluate("x=>feed(x)", data)
        if manual:
            page.wait_for_function("performance.now()>audit.speechEnd+900")
            assert page.evaluate("audit.uploads.length") == uploads
            page.click("#talk")
        page.wait_for_function("count=>audit.audible.length>count", arg=count)
        result = page.evaluate(
            """i=>({
         delay: Math.round(audit.audible[i]-audit.speechEnd),
         detection: Math.round(audit.uploads.at(-1)-audit.speechEnd),
         processing: Math.round(audit.audible[i]-audit.uploads.at(-1)),
         transcript: document.querySelectorAll('.student div')[audit.uploads.length-1].textContent
        })""",
            count,
        )
        print("manual" if manual else "auto", n, result, flush=True)
        assert page.evaluate("audit.uploads.length") == uploads + 1
        assert not page.evaluate("micOn()")
        assert result["delay"] > 0
        return result

    fresh()
    page.click("#auto")
    for i in [0, 3, 5]:
        listen()
        turn(i)
        listen()
        assert page.evaluate("audit.starts.length===audit.ends.length")
        assert page.evaluate("audit.leaks.length===0")
    assert page.evaluate("audit.tracks.length===1")
    assert page.evaluate(
        "audit.previews.some(x=>x.at<x.end && x.at<audit.uploads[x.uploads])"
    )
    assert page.evaluate(
        "audit.audible.some((t,i)=>audit.parts[i+1]?.[0].endsWith('part=1') && t<audit.responses[i+1])"
    )
    print(
        "draft before speech ended and first audio before second WAV ready", flush=True
    )
    assert page.evaluate("audit.parts[1][1] < audit.ends[0]")
    assert page.evaluate("audit.parts.slice(2).every((part,i)=>part[1]>=audit.ends[i])")
    assert page.evaluate("audit.parts.length===audit.audible.length")
    print(
        "prefetch and automatic resumption",
        page.evaluate("audit.parts.length"),
        flush=True,
    )
    turn(7)
    page.wait_for_selector(".assistant")
    released()
    assert not page.is_visible("#buttons")
    assert "trainer" in page.inner_text(".assistant")
    page.wait_for_function(
        "document.querySelector('#status').textContent.includes('trainer')"
    )
    assert page.evaluate("audit.leaks.length===0")
    print("distress stopped recording", flush=True)

    fresh()
    page.click("#talk")
    page.wait_for_selector(".live")
    turn(0, True)
    released()
    page.wait_for_function(
        "document.querySelector('#status').textContent.startsWith('Your turn')"
    )
    count = page.evaluate("audit.audible.length")
    page.locator(".label button").last.click()
    page.wait_for_function("n=>audit.audible.length>n", arg=count)
    page.wait_for_function(
        "document.querySelector('#status').textContent.startsWith('Your turn')"
    )
    assert page.evaluate("audit.audible.length") == 2 * count
    assert page.evaluate("audit.uploads.length===1 && audit.leaks.length===0")
    print("manual and full replay passed", flush=True)
    page.click("#auto")
    listen()
    page.click("#auto")
    released()
    page.click("#auto")
    listen()
    page.click("#pause")
    page.wait_for_selector(".assistant")
    released()
    assert page.evaluate("audit.uploads.length===1")
    assert not page.is_visible("#buttons")
    print("stop mic and break passed", flush=True)
    fresh()
    page.click("#auto")
    listen()
    page.click("#finish")
    page.wait_for_selector("#reset")
    released()
    assert page.evaluate("audit.uploads.length===0")
    fresh()
    page.evaluate("""()=>{const original = navigator.mediaDevices.getUserMedia;
      navigator.mediaDevices.getUserMedia = () => new Promise(resolve=>{
        window.grant = async()=>resolve(await original());
      });}""")
    page.click("#talk")
    page.click("#help")
    page.click("#close")
    page.evaluate("grant()")
    page.wait_for_function(
        "audit.tracks.length===1 && audit.tracks[0].readyState==='ended'"
    )
    assert page.is_enabled("#talk")
    print("review and late permission release passed", flush=True)
    fresh()
    page.click("#auto")
    listen()
    data = base64.b64encode((AUDIO / "turn7.ogg").read_bytes()).decode()
    page.evaluate("x=>feed(x)", data)
    page.wait_for_selector("#draft:not([hidden])")
    assert page.locator(".turn").count() == 1
    page.click("#auto")
    released()
    page.wait_for_timeout(950)
    assert page.evaluate("audit.uploads.length===0 && audit.parts.length===0")
    assert page.locator(".turn").count() == 1
    print("cancelled partial cannot trigger distress or a reply", flush=True)
    fresh()
    page.route("**/partial", lambda route: route.abort())
    page.click("#auto")
    listen()
    assert "Sarah" in turn(0)["transcript"]
    page.click("#auto")
    released()
    print("full recording fallback after preview failure passed", flush=True)
    assert not problems, problems


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(
            args=["--autoplay-policy=no-user-gesture-required"] + sys.argv[2:]
        )
        run(browser.new_page())
        browser.close()
