"""Optional development check. Requires Playwright and a Chromium binary."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

cli = Path(__file__).resolve().parents[1] / "scripts" / "review.py"


def run():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        demo = root / "demo"
        mac = root / "mac"
        subprocess.run([sys.executable,str(cli),"--demo","--no-images","--year","2026","--tz","+08:00",
                        "--out",str(mac)],check=True)
        subprocess.run([sys.executable, str(cli), "--demo-extended", "--no-images", "--year", "2026", "--out", str(demo)], check=True)
        sample = root / "only.csv"
        sample.write_text("timestamp,model,client\n2026-05-16,"+"qwen3-"+"v"*90+",API\n", encoding="utf8")
        subprocess.run([sys.executable, str(cli), "--no-images", "--input", str(sample), "--year", "2026",
                        "--out", str(root)], check=True)
        catalog = root / "catalog"
        mixed = root / "mixed.csv"
        many = root / "many.csv"
        many.write_text("date,client,model,total_tokens\n"+"\n".join(
            f"2026-01-01,Client {i},gpt-5.{i},{i+1}" for i in range(65)),encoding="utf8")
        subprocess.run([sys.executable,str(cli),"--no-images","--input",str(many),"--year","2026",
                        "--out",str(root/"many")],check=True)
        mixed.write_text("timestamp,model,client,total_tokens\n2026-01-01,auto,Qoder IDE,50\n"
                         "2026-01-02,mode-123,OpenCode,11\n2026-01-03,qwen3,Qoder IDE,12\n"
                         "2026-01-04,,Qoder CLI,8\n2026-01-20,qwen3,Qoder IDE,0\n"
                         "2026-05-04,qwen3,Qoder IDE,61\n2026-05-17,qwen3,Qoder IDE,7\n",encoding="utf8")
        subprocess.run([sys.executable,str(cli),"--no-images","--input",str(mixed),"--year","2026",
                        "--out",str(catalog)],check=True)
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        for width in (1280, 390, 320):
            page = browser.new_page(viewport={"width": width, "height": 940}, offline=True)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("request", lambda req: errors.append(req.url) if not req.url.startswith('file:') else None)
            page.set_default_timeout(15000)
            page.set_content((mac/"report.html").read_text(encoding="utf8"))
            assert "33,052,780" in page.locator("#metrics").inner_text()
            assert page.locator("#best-partner dd span").inner_text()=="阿里巴巴 · OpenCode"
            assert page.locator("#best-partner dd strong").inner_text()=="qwen3-coder"
            assert page.locator("#best-partner img").evaluate_all("els=>els.map(e=>e.dataset.brand)")==["alibaba","opencode"]
            assert page.locator("#story img").get_attribute("data-brand")=="qwen"
            assert page.locator("#ranks label img").count()>=6
            assert page.locator("img.ai-logo").evaluate_all(
                "els=>els.every(e=>e.src.startsWith('data:image/png;base64,')&&e.naturalWidth===96)")
            assert page.locator("#chart path.line").count()==7
            assert page.locator("#ranks input:checked").count()==7
            assert "用量高峰" in page.locator("#metrics").inner_text()
            assert "活跃日均" in page.locator("#metrics").inner_text()
            assert "qwen3-coder" in page.locator("#story").inner_text()
            assert "2026.01.01" in page.locator("#dates").inner_text()
            assert page.locator("#progress").count()==1
            assert page.locator("#months tbody tr").count()==15
            assert page.locator("#months tr.sum td:first-child").all_inner_texts()==["上半年","下半年","全年"]
            assert page.locator("#months tbody tr:last-child td:last-child").get_attribute("title").startswith("33,052,780 Token")
            assert page.locator("#months tbody tr:last-child").inner_text().count("有记录")==1
            assert page.locator("#months tbody tr:first-child").inner_text().count("—")>=3
            assert page.locator("#ranks .total td").nth(1).inner_text()=="33,052,780"
            assert page.locator(".pie[data-dimension=model] .inside strong").inner_text()=="18.47%"
            assert page.locator(".pie[data-dimension=model] .inside span").inner_text()=="qwen3-coder"
            assert page.locator(".pie").count()==3
            assert page.evaluate("document.documentElement.scrollWidth")==width
            if len(sys.argv)>1:
                page.screenshot(path=sys.argv[1]+"mac-"+str(width)+".png",full_page=True)
            page.locator("#months tbody tr:last-child td:last-child").click()
            assert "33,052,780 Token" in page.locator("#month-value").inner_text()
            page.locator("#all-ranks").uncheck()
            page.locator("#ranks input").first.check()
            assert page.locator("#legend button[aria-pressed=true]").count()==1
            page.locator("[data-group=client]").click()
            assert page.locator("#all-curves").is_checked()
            page.locator("[data-group=model]").click()
            assert page.locator("#chart path.line").count()==1
            page.locator("#metric").select_option("records")
            assert page.locator("#all-curves").is_checked()
            page.locator("#metric").select_option("tokens")
            assert page.locator("#ranks input:checked").count()==1
            page.locator("#all-curves").check()
            assert page.locator("#chart path.line").count()==7
            page.locator("#search").fill("Codex")
            assert page.locator("#ranks label").all_text_contents()==["gpt-5.4","gpt-5.5"]
            assert "筛选小计" in page.locator("#ranks .total").inner_text()
            assert "9,996,591" in page.locator("#ranks .total").inner_text()
            assert "全选结果" in page.locator("#rankall-label").inner_text()
            page.locator("#ranks summary").first.click()
            assert "ChatGPT" in page.locator("#ranks details").first.inner_text()
            page.locator("#all-ranks").uncheck()
            assert page.locator("#chart path.line").count()==5
            assert page.locator("#ranks details").first.get_attribute("open") is not None
            assert page.locator("#all-curves").evaluate("el=>el.indeterminate")
            page.locator("#search").fill("never-a-model")
            assert page.locator("#all-ranks").is_disabled()
            assert "没有匹配" in page.locator("#ranks").inner_text()
            page.locator("#reset").click()
            assert not page.locator("#search").input_value()
            assert page.locator("#ranks input:checked").count()==7
            page.locator("[data-group=vendor]").click()
            page.locator("#search").fill("gpt-5.4")
            assert page.locator("#ranks label").all_text_contents()==["OpenAI"]
            page.locator("#ranks summary").first.click()
            assert "gpt-5.4" in page.locator("#ranks details").first.inner_text()
            page.locator("#chapters a[href='#monthly']").click()
            page.locator('#chapters a[href="#monthly"][aria-current]').wait_for()
            assert page.locator("#progress").evaluate("el=>el.getBoundingClientRect().width")>0
            page.goto("about:blank")
            page.set_content((root/"many/report.html").read_text(encoding="utf8"))
            assert page.locator("#more").is_visible()
            page.locator("#more").click()
            assert page.locator("#more").get_attribute("aria-expanded")=="true"
            assert page.locator("#legend").evaluate("el=>el.scrollHeight<=el.clientHeight+1")
            page.locator("#more").click()
            assert page.locator("#more").get_attribute("aria-expanded")=="false"
            assert page.locator(".pie[data-dimension=model] .slice").count()==11
            assert page.locator(".pie[data-dimension=model] .portion span").all_text_contents().count("其他")==1
            assert page.evaluate("document.documentElement.scrollWidth")==width
            page.goto("about:blank")
            page.set_content((demo / "report.html").read_text(encoding="utf8"))
            partner=page.locator("#metrics dl:last-child")
            assert partner.locator("dt").inner_text()=="最佳搭子"
            assert partner.locator("dd span").inner_text()=="OpenAI · Codex"
            assert partner.locator("dd strong").inner_text()=="gpt-6.1-sol"
            assert partner.locator("img").evaluate_all("els=>els.map(e=>e.dataset.brand)")==["openai","codex"]
            assert page.locator("#legend .ai-logo").count()>7
            assert page.locator("#timeline .ai-logo").count()>1
            assert page.locator("#months .ai-logo").count()>5
            assert partner.locator("dd strong").bounding_box()["y"]>partner.locator("dd span").bounding_box()["y"]
            if width>720:
                assert partner.bounding_box()["x"]>page.locator("#metrics dl").nth(3).bounding_box()["x"]
            else:
                assert partner.bounding_box()["y"]>page.locator("#metrics dl").nth(3).bounding_box()["y"]
            assert page.locator("#chart path.line").count() > 7
            assert page.locator("#timeline li").count() >= 3
            assert "全年趋势" in page.locator("#trend").inner_text()
            assert "半月趋势" not in page.locator("body").inner_text()
            assert "推定" not in page.content()
            labels=page.locator("#ranks label").all_text_contents()
            assert labels.count("Kimi-K3")==1 and labels.count("GLM-5.1")==1,labels
            assert page.locator("#ranks small").count()==len(labels)
            assert page.locator("#ranks details").count()==len(labels)
            assert page.locator(".pie").count()==3
            for group in ("model","vendor","client"):
                pie=page.locator(f".pie[data-dimension={group}]")
                assert 1<=pie.locator(".slice").count()<=11
                assert pie.locator(".slice").count()==pie.locator("button").count()
                assert pie.locator(".slice").evaluate_all("arcs=>Math.abs(arcs.reduce((a,c)=>a+Number(c.dataset.share),0)-1)<1e-8")
            assert page.locator("#chapters a[aria-current]").get_attribute("href")=="#overview"
            if len(sys.argv)>1:
                page.locator("#distribution").screenshot(path=sys.argv[1]+"brands-"+str(width)+".png")
            page.locator("#client-check summary").click()
            lookup=page.locator("#client-search")
            lookup.fill("anti-gravity")
            found=page.locator("#client-list .client-line")
            assert found.count()==1 and "Antigravity" in found.inner_text()
            assert found.locator("img").get_attribute("data-brand")=="antigravity"
            assert "432,000 Token" in found.inner_text() and "6 条记录" in found.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth")==width
            if len(sys.argv)>1:
                page.locator("#client-check").screenshot(path=sys.argv[1]+"check-"+str(width)+".png")
            lookup.fill("dsh")
            assert found.count()==1 and "DeepSeek Harness" in found.inner_text()
            assert found.locator("img").get_attribute("data-brand")=="deepseek"
            assert "384,000 Token" in found.inner_text() and "12 条记录" in found.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth")==width
            if len(sys.argv)>1:
                page.locator("#client-check").screenshot(path=sys.argv[1]+"dsh-"+str(width)+".png")
            for query,label in (("dumate","百度搭子"),("文心AI","百度文心"),("LibLib.tv","LibTV")):
                lookup.fill(query)
                assert found.count()==1 and label in found.inner_text()
            for query,label in (("Hermess","Hermes"),("Open Claw","OpenClaw"),("Cursor","Cursor"),
                                ("Grok CLI","Grok Build"),("Grok 网页","Grok"),("Meta AI","Meta AI")):
                lookup.fill(query)
                assert found.count()==1 and label in found.inner_text(),query
            for name in ("千问办公","WPS AI","豆包办公","Trae CLI","通义灵码","CoPaw","悟空"):
                lookup.fill(name)
                assert found.count()==1,name
            assert "按任务汇总" in found.inner_text()
            lookup.fill("WPS AI")
            assert found.locator("img").get_attribute("data-brand")=="wps"
            assert "仅有记录" in found.inner_text() and "Token 未知" in found.inner_text()
            lookup.fill("")
            page.locator("#client-check summary").click()
            page.locator("#chapters a[href='#overview']").click()
            assert page.locator("#chart path.line").evaluate_all("paths=>paths.some(p=>p.getAttribute('d').includes('C'))")
            assert page.locator("#chart .point[data-period]").count()>40
            assert page.locator("#ranking").evaluate("e => e.scrollWidth <= e.clientWidth")
            assert page.evaluate("document.documentElement.scrollWidth") == width
            if len(sys.argv) > 1:
                page.screenshot(path=sys.argv[1]+str(width)+".png", full_page=True)
                page.locator("#metrics").screenshot(path=sys.argv[1]+"metrics-"+str(width)+".png")
            page.locator(".pie button").first.click()
            assert page.locator(".pie").first.locator("button[aria-pressed=true]").count()==1
            for section in ("list","trend","distribution","leaders","monthly","overview"):
                page.locator(f'#chapters a[href="#{section}"]').click()
                page.locator(f'#chapters a[href="#{section}"][aria-current]').wait_for()
                assert abs(page.locator("#topbar").bounding_box()["y"])<1
                assert page.locator("#"+section).bounding_box()["y"]>=page.locator("#topbar").bounding_box()["height"]-1
            page.evaluate("document.querySelector('#list').scrollIntoView()")
            page.locator('#chapters a[href="#list"][aria-current]').wait_for()
            for group in ("model","client","vendor"):
                page.locator(f'[data-group={group}]').click()
                available=page.locator("#ranks input:enabled").count()
                assert page.locator("#all-curves").is_checked()
                assert page.locator("#chart path.line").count()==available
                page.locator("#all-curves").uncheck()
                assert page.locator("#chart path.line").count()==0
                assert not page.locator("#all-ranks").is_checked()
                page.locator("#legend button").first.click()
                assert page.locator("#chart path.line").count()==1
                assert page.locator("#all-ranks").evaluate("el=>el.indeterminate")
                page.locator("#all-ranks").check()
                assert page.locator("#chart path.line").count()==available
            assert page.locator("#ranks label").all_text_contents().count("智谱")==1
            assert page.locator("#ranks label").all_text_contents().count("其他")==1
            page.locator('[data-format=share]').click()
            assert "%" in page.locator("#chart").text_content()
            page.locator('[data-group=client]').click()
            page.locator("#metric").select_option("records")
            assert partner.locator("dd strong").inner_text()=="gpt-6.1-sol"
            assert "ChatGPT" in page.locator("#ranks").inner_text()
            page.locator("#chart").focus()
            page.keyboard.press("ArrowLeft")
            assert page.locator("#tooltip").is_visible()
            page.locator("#search").fill("codex")
            assert page.locator("#ranks label").count() == 1
            page.locator("[data-group=model]").click()
            page.locator("#metric").select_option("tokens")
            page.locator("[data-format=value]").click()
            page.locator("#search").fill("dumate")
            assert page.locator("#ranks label").all_text_contents()==["ERNIE-5.0"]
            page.locator("#search").fill("muse-spark")
            assert page.locator("#ranks label").all_text_contents()==["Muse Spark"]
            assert "OpenClaw" in page.locator("#ranks small").inner_text()
            page.locator("#search").fill("Hermess")
            assert page.locator("#ranks label").all_text_contents()==["Grok-4.5"]
            page.locator("#search").fill("Grok")
            assert page.locator("#record-trend").inner_text()=="只看匹配项的趋势"
            page.locator("#record-trend").click()
            assert page.locator("#metric").input_value()=="tokens"
            assert page.locator("#chart path.line").count()==2
            assert page.locator("#legend button:visible").count()==2
            page.locator("#search").fill("missing-client-9999")
            assert page.locator("#record-trend").is_hidden()
            page.locator("#search").fill("LibTV")
            assert page.locator("#record-trend").inner_text()=="按记录数查看匹配项的趋势"
            assert set(page.locator("#ranks label").all_text_contents())=={"HappyWan Prime","Seedance 2.0"}
            assert page.locator("#ranks small img[data-brand=libtv]").count()==2
            page.locator("#record-trend").click()
            assert page.locator("#metric").input_value()=="records"
            assert page.locator("#search").input_value()=="LibTV"
            assert page.locator("#chart path.line").count()==2
            assert page.locator('#chart .point[data-name="HappyWan Prime"]').count()==14
            assert page.locator('#chart .point[data-name="Seedance 2.0"]').count()==24
            assert page.evaluate("document.documentElement.scrollWidth")==width
            if len(sys.argv)>1:
                page.locator("#trend").screenshot(path=sys.argv[1]+"models-"+str(width)+".png")
            page.goto("about:blank")
            page.set_content((root / "report.html").read_text(encoding="utf8"))
            assert page.locator("#metric").input_value() == "records"
            assert page.locator("#best-partner").count()==0
            assert page.locator(".pie .slice").count()==3
            assert "记录数占比" in page.locator("#distribution").inner_text()
            assert page.locator("#chart circle.point").count() == 1
            page.locator("#coverage summary").first.click()
            assert page.locator("#coverage-grid button").count() >= 12
            page.locator("#coverage-grid button").nth(4).click()
            assert "仅有记录" in page.locator("#monthread").inner_text()
            assert page.evaluate("document.documentElement.scrollWidth") == width
            page.goto("about:blank")
            page.set_content((catalog/"report.html").read_text(encoding="utf8"))
            assert partner.locator("dd strong").inner_text()=="qwen3"
            assert page.locator("#ranks label").all_text_contents()==["qwen3","其他"]
            assert page.locator("#ranks label").nth(1).locator("img").count()==0
            assert "其他" not in page.locator("#timeline").inner_text()
            assert page.locator(".pie[data-dimension=vendor] .slice").count()==2
            points=page.locator('.point[data-name="qwen3"]')
            assert points.evaluate_all("p=>p.map(c=>[+c.dataset.period,+c.dataset.value])")==[[1,12],[2,0],[9,61],[10,7]]
            paths=page.locator("#chart path.line").evaluate_all(
                "p=>Object.fromEntries(p.map(c=>[c.dataset.name,c.getAttribute('d')]))")
            assert paths["qwen3"].count("M")==2 and paths["qwen3"].count("C")==2
            # Only period 1 is observed for the grouped category. Never draw it at
            # zero for periods with observations of a different model.
            assert paths["其他"].count("M")==1 and "C" not in paths["其他"]
            page.locator('[data-format=share]').click()
            assert abs(float(points.first.get_attribute('data-value'))-1200/81)<1e-8
            assert points.count()==3
            assert page.evaluate("document.documentElement.scrollWidth") == width
            assert not errors, errors
            page.close()
        browser.close()
        print("Offline browser checks passed at 1280, 390 and 320 px.")


if __name__ == "__main__":
    run()
