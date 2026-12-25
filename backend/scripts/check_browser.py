from pathlib import Path
import os
import subprocess
import time
from playwright.sync_api import sync_playwright

fixture=Path("browser-fixture.mp4")
subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=red:s=320x180:r=10:d=3","-f","lavfi","-i","color=c=blue:s=320x180:r=10:d=3","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",str(fixture)],check=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None,headless=True,args=["--no-sandbox","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"])
    context=browser.new_context(viewport={"width":1440,"height":940},permissions=["camera","microphone"])
    page=context.new_page();errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("http://127.0.0.1:8877/",wait_until="networkidle")
    assert "COLOR BASELINE" in page.locator("#engine-status").inner_text()
    page.locator("#camera").fill("Entrance")
    page.locator("#file").set_input_files(str(fixture))
    page.locator("#authorized").check()
    with page.expect_response(lambda r:r.url.endswith("/api/recordings") and r.request.method=="POST",timeout=60000) as upload:
        page.locator("#upload").click()
    assert upload.value.status==201,upload.value.text()
    page.wait_for_function("document.querySelector('#upload-status').textContent.includes('frames indexed')")
    page.locator("#query").fill("red")
    with page.expect_response(lambda r:r.url.endswith("/api/search") and r.request.method=="POST") as search:
        page.locator("#search").click()
    assert search.value.status==200
    page.locator(".hit").first.wait_for()
    assert "Entrance" in page.locator(".hit-title").first.inner_text()
    page.screenshot(path="browser-desktop.png",full_page=True)
    page.locator(".hit-actions button").first.click()
    page.wait_for_function("document.querySelector('#clip-player').readyState >= 1",timeout=30000)
    assert page.locator("#clip-player").evaluate("(v)=>v.duration")>0
    page.locator("#close-dialog").click()
    page.set_viewport_size({"width":390,"height":844})
    page.screenshot(path="browser-mobile.png",full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.set_viewport_size({"width":1440,"height":940})
    # Camera test uses Chromium's fake webcam device, not a physical camera.
    page.locator("#camera").fill("Simulated webcam")
    with page.expect_response(lambda r:r.url.endswith("/api/recordings") and r.request.method=="POST",timeout=65000) as camera:
        page.locator("#record-camera").click()
    assert camera.value.status==201,camera.value.text()
    page.wait_for_function("document.querySelector('#recording-status').textContent.includes('indexed')")
    assert not errors,errors
    print("PASS: browser upload, source refresh, search, evidence playback, responsive layout, simulated webcam record/index, no JS runtime errors.")
    browser.close()
