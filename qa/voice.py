"""Exercise the conversation loop without recording or transmitting real audio."""
import sys
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page()
    page.add_init_script("""window.turns=[]; window.replies=[];
      window.SpeechRecognition=class {
        start(){window.mic=this; turns.push(this.lang)}
        abort(){}
      };
      window.speechSynthesis.speak=u=>window.replies.push(u);
      window.speechSynthesis.cancel=()=>{};
    """)
    page.goto(sys.argv[1], wait_until="networkidle")
    expect(page.locator("#home-voice")).to_have_accessible_name("Voice Assistant")
    for width in (320,390,1366):
        page.set_viewport_size({"width":width,"height":850})
        page.click("#home-voice")
        expect(page.locator("#home-conversation")).to_be_visible()
        expect(page.locator("#view-home")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#home-voice")
    page.click("#hero-mic")
    page.evaluate("()=>{mic.onresult({results:[[{transcript:'Find hospital near me'}]]});mic.onend()}")
    expect(page.locator("#home-reply")).to_contain_text("Hamidia Hospital")
    page.locator("#home-reply summary").filter(has_text="Jai Prakash").click()
    page.evaluate("replies.at(-1).onend()")
    page.evaluate("()=>{mic.onresult({results:[[{transcript:'brain MRI price in this hospital'}]]});mic.onend()}")
    expect(page.locator("#home-reply summary")).to_have_count(1)
    expect(page.locator("#home-reply summary")).to_contain_text("₹1,338")
    page.click("#home-stop")
    page.evaluate("()=>{turns.length=0;replies.length=0}")
    page.click("#nav-assistant")
    page.click("#asst-form #voice-input")
    expect(page.locator("#voice-stop")).to_be_enabled()
    for i, question in enumerate(["knee pain", "Bhopal"]):
        page.evaluate("text=>{mic.onresult({results:[[{transcript:text}]]});mic.onend()}", question)
        page.wait_for_function("n=>replies.length===n", arg=i+1)
        assert page.evaluate("replies.at(-1).text.length") > 0
        page.evaluate("replies.at(-1).onend()")
    assert page.evaluate("turns.length") == 3
    expect(page.locator("#asst-result")).to_contain_text("Bansal Hospital")
    page.click("#voice-stop")
    page.evaluate("replies.at(-1).onend()")
    assert page.evaluate("turns.length") == 3
    expect(page.locator("#voice-stop")).to_be_disabled()
    page.select_option("#lang-select","hi")
    page.click("#voice-input")
    assert page.evaluate("turns.at(-1)") == "hi-IN"
    page.evaluate("mic.onerror()")
    expect(page.locator("#voice-input")).to_be_enabled()
    assert len([f for f in page.request.get(sys.argv[1]+"/api/catalog").json()["facilities"] if f["district"]=="Bhopal"])==7
    print("Passed English conversation, follow-up, stop, Hindi selection, microphone error, catalog")
    browser.close()
