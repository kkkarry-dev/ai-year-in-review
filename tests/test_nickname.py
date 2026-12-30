"""Public display names are independent of the project's fixed attribution."""
import json
import sys
import unittest
from unittest.mock import patch

import test_review as core
import test_mac_merge as mac
from test_sharing import AUTHOR,PROFILE,assert_credit
sys.path.insert(0,str(core.CLI.parent))


class Nickname(unittest.TestCase):
    setUp,put,run_cli,read=core.Review.setUp,core.Review.put,core.Review.run_cli,core.Review.read

    def test_named_qoder_is_separate_from_qwen_coder(self):
        from share import Annual, annual_cover, square, poster
        from sharing import share_data, hero
        from poster import Poster
        src=self.put("usage.csv","date,model,client,total_tokens",
                     "2026-05-07,qwen3-coder,Qoder,60","2026-05-08,qwen3-coder,qoder,90")
        d=self.read("--input",src,"--year","2026","--nickname","  Karry  ")
        self.assertEqual(d["nickname"],"Karry")
        self.assertIn("<h1>Karry 的 AI 使用年报</h1>",(self.out/"report.html").read_text(encoding="utf8"))
        self.assertEqual(d["display"]["best_partner"],
                         dict(model="qwen3-coder",vendor="阿里巴巴",client="Qoder",tokens=150))
        annual=Annual(d)
        page=annual_cover(annual)
        self.assertIn("Karry 的 AI 使用年报",page.labels)
        self.assertIn("Qoder",page.labels)
        self.assertIn("qwen3-coder",page.labels)
        self.assertTrue({"qoder","qwen"}<={item[0] for item in page.logos})
        self.assertFalse(page.missing)
        assert_credit(self,page,"cover.png")
        for p in [square(annual,1),poster(annual)]:
            self.assertIn("Karry 的 AI 年报",p.labels)
            self.assertFalse(p.missing)
        old=Poster()
        hero(old,share_data(d))
        self.assertIn("Karry 的 AI 使用年报",old.labels)

    def test_no_implicit_nickname(self):
        from share import Annual,annual_cover
        path=self.put("usage.csv","date,model,client,total_tokens,username,nickname",
                      "2025-05-07,gpt-5.4,Qoder,60,PRIVATE-USER,PRIVATE-NAME")
        with patch.dict("os.environ",USER="PRIVATE",GIT_AUTHOR_NAME="PRIVATE"):
            d=self.read("--input",path)
        self.assertNotIn("nickname",d)
        page=annual_cover(Annual(d))
        self.assertIn("我的 AI 使用年报",page.labels)
        self.assertNotIn("PRIVATE",str(page.labels))
        self.assertIn("<h1>我的 AI 使用年报</h1>",(self.out/"report.html").read_text(encoding="utf8"))
        assert_credit(self,page,"cover.png")

    def test_chinese_name_redraw_and_clear(self):
        from share import Annual,annual_cover
        from replay import load_replay
        self.read("--demo","--nickname","阿凯同学")
        src=self.out/"summary.json"
        d=load_replay(src)
        self.assertEqual(d["nickname"],"阿凯同学")
        page=annual_cover(Annual(d))
        self.assertIn("阿凯同学的 AI 使用年报",page.labels)
        self.assertFalse(page.missing)
        for name,expected in [("Lin","Lin 的 AI 使用年报"),("   ","我的 AI 使用年报")]:
            self.out=self.home/("new" if name.strip() else "clear")
            d2=mac.MacMerge.run_v7(self,"--from-summary",src,"--nickname",name,"--no-images")
            self.assertEqual(d2["totals"],d["totals"])
            self.assertIn(expected,annual_cover(Annual(d2)).labels)
            self.assertNotIn("阿凯同学",str(d2))

    def test_nickname_boundaries_and_mixed_names(self):
        from sharing import public_nickname
        for name in ("春夏秋冬山川湖海","abcdefghijklmn","春夏秋冬abcdefg","abcdefg春夏秋冬"):
            self.assertEqual(public_nickname(name),name)
            for extra in ("山","X","Extra"*20):
                short=public_nickname(name+extra)
                self.assertEqual(short,name+"...")
                self.assertEqual(public_nickname(short),short)
        self.assertEqual(public_nickname("abcdefghijklm山"),"abcdefghijklm...")
        self.assertIsNone(public_nickname("abcdefghijklmnosk-secret"))

    def test_one_short_name_across_report_images_and_replay(self):
        from share import Annual,annual_cover,poster,square
        from sharing import hero,share_data
        from poster import Poster
        from replay import load_replay
        name="春夏秋冬山川湖海"
        raw=name+"超长部分不公开"
        d=self.read("--demo","--nickname",raw)
        self.assertEqual(d["nickname"],name+"...")
        for filename in ("summary.json","report.html"):
            val=(self.out/filename).read_text(encoding="utf8")
            self.assertIn(name+"...",val)
            self.assertNotIn(raw,val)
        a=Annual(load_replay(self.out/"summary.json"))
        old=Poster()
        hero(old,share_data(d))
        for page,tail in [(annual_cover(a),"使用年报"),(old,"使用年报"),
                          (square(a,1),"年报"),(poster(a),"年报")]:
            self.assertIn(name+"... 的 AI "+tail,page.labels)
            self.assertFalse(page.missing)

    def test_replay_drops_unsafe_label(self):
        from replay import load_replay
        d=self.read("--demo")
        d["nickname"]="</script><script>alert(1)</script>"
        self.assertNotIn("nickname",load_replay(self._save(d)))

    def test_every_standalone_card_and_grid_keeps_the_same_display_name(self):
        from share import Annual,mac_pages
        from sharing import render_pages,share_data
        data=self.read("--demo")
        for prefix,demo in (("春夏秋冬山川湖海",True),("W"*14,False)):
            data.update(nickname=prefix+"不显示",demo=demo)
            for pages,total in ((mac_pages(Annual(data)),12),(render_pages(share_data(data)),11)):
                checked=[]
                for filename,page in pages:
                    with self.subTest(prefix=prefix,filename=filename):
                        checked.append(filename)
                        labels="|".join(page.labels)
                        self.assertEqual(labels.count(prefix+"..."),9 if filename=="preview.png" else 1)
                        self.assertNotIn("不显示",labels)
                        self.assertNotIn("…",next(s for s in page.labels if prefix in s))
                        self.assertFalse(page.missing)
                        assert_credit(self,page,filename)
                self.assertEqual(len(checked),total)

    def _save(self,d):
        p=self.home/"import.json"
        p.write_text(json.dumps(d),encoding="utf8")
        return p

    def test_quiet_credit_and_fixed_identity(self):
        from sharing import draw_credit
        from poster import Poster
        for width in (1280,1080):
            page=Poster(116,"254EEB",width)
            with patch.object(page,"text",wraps=page.text) as track:
                draw_credit(page,58,"FFFFFF","87F0DA")
            for name in (AUTHOR,PROFILE):
                calls=[args for args,kw in track.call_args_list if args[2]==name]
                self.assertEqual(len(calls),1)
                self.assertLessEqual(calls[0][3],21)
                self.assertNotIn(calls[0][4],("FFFFFF","87F0DA"))
                self.assertEqual(calls[0][6],"right")
            assert_credit(self,page,"banner")
