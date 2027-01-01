"""Tests for the page of flip cards that render_cards.py writes, in a real browser.

The page's own script turns and moves the cards, so only a browser can show that it works. Each run opens a
page in headless Chrome, uses it as a reader does, and records what is shown after each step. The key presses
are simulated, so check real keys by hand too. Without Chrome or Chromium, these tests are skipped.
"""

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/chapter-deck/skills/flashcard-chapter"
SCRIPT = SKILL / "scripts/render_cards.py"
MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CHROME = next(filter(None, map(shutil.which, (
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", MAC_CHROME))), None)

# Added to a copy of the page, after the page's own script. `layout` is what the page looks like when it
# opens, `steps` what it shows after each action.
PROBE = r"""<pre id="probe"></pre><script>(function(){
  var cards=[].slice.call(document.querySelectorAll('.card')),steps={},printed=0,delays=null;
  window.print=function(){printed++;};
  // How long after a click or a key a card starts to turn. Read before the animation is switched off.
  if(document.documentElement.classList.contains('js')){
    var on=document.querySelector('.card.active');
    var delay=function(){return getComputedStyle(on.querySelector('.front')).transitionDelay;};
    on.click();delays={click:delay()};
    document.body.dispatchEvent(new KeyboardEvent('keydown',{key:' ',bubbles:true,cancelable:true}));
    delays.key=delay();
  }
  // Without the animation, a turned card is in its final position at once.
  var still=document.createElement('style');still.textContent='*{transition:none!important}';
  document.head.appendChild(still);
  // The faces that the reader can see: a face that is turned away has a transform.
  function facing(c){return ['front','back'].filter(function(f){
    return getComputedStyle(c.querySelector('.'+f)).transform==='none';});}
  function byId(id){return document.getElementById(id);}
  function shown(){return cards.filter(function(c){return getComputedStyle(c).display!=='none';});}
  function record(name,more){
    var on=shown(),c=on[0];
    steps[name]=Object.assign({shown:on.map(function(x){return cards.indexOf(x)+1;}),
      flipped:c?c.classList.contains('flipped'):null,facing:c?facing(c):null,
      frontHidden:c?c.querySelector('.front').getAttribute('aria-hidden'):null,
      backHidden:c?c.querySelector('.back').getAttribute('aria-hidden'):null,
      count:byId('count').textContent,hash:location.hash,theme:document.documentElement.dataset.theme,
      printed:printed},more||{});
  }
  // Returns false when the page stopped the browser's own action for this key.
  function key(k,target,more){
    return (target||document.body).dispatchEvent(new KeyboardEvent('keydown',
      Object.assign({key:k,bubbles:true,cancelable:true},more)));
  }
  function press(name,k,target,more){var free=key(k,target,more);record(name,{free:free});}
  record('start');
  function box(e){var b=e.getBoundingClientRect();return {top:b.top,bottom:b.bottom,left:b.left,right:b.right};}
  var sizes=[];
  [].forEach.call(document.body.querySelectorAll('*'),function(e){
    var own=[].some.call(e.childNodes,function(n){return n.nodeType===3&&n.textContent.trim();});
    if(own&&!e.closest('script,#probe'))sizes.push(parseFloat(getComputedStyle(e).fontSize));});
  var cut=0;
  function measureFaces(){var faces=[];cards.forEach(function(c){
    if(getComputedStyle(c).display==='none')return;
    var pair=['.front','.back'].map(function(q){
      var f=c.querySelector(q),s=getComputedStyle(f);
      cut=Math.max(cut,f.scrollHeight-f.clientHeight,f.scrollWidth-f.clientWidth);
      return {box:box(f),visibility:s.visibility,display:s.display,transform:s.transform,
        backface:s.backfaceVisibility};});
    faces.push({card:box(c),front:pair[0],back:pair[1]});});return faces;}
  var faces=measureFaces();
  var layout={js:document.documentElement.classList.contains('js'),smallest:Math.min.apply(null,sizes),cut:cut,
    faces:faces,nav:getComputedStyle(byId('nav')).display,
    sideways:document.documentElement.scrollWidth-document.documentElement.clientWidth};
  if(document.documentElement.classList.contains('js')){
    press('space',' ');press('spaceAgain',' ');press('enter','Enter');press('enterAgain','Enter');
    shown()[0].click();record('click');
    press('next','ArrowRight');press('turned',' ');press('previous','ArrowLeft');press('atStart','ArrowLeft');
    press('end','End');press('atEnd','ArrowRight');press('home','Home');
    press('pageDown','PageDown');press('pageUp','PageUp');
    byId('next').click();record('nextButton');byId('prev').click();record('prevButton');
    byId('turn').click();record('turnButton');byId('turn').click();record('turnButtonAgain');
    press('spaceOnButton',' ',byId('turn'));press('enterOnButton','Enter',byId('turn'));
    press('spaceOnIntro',' ',document.querySelector('summary'));
    press('altLeft','ArrowRight',null,{altKey:true});press('ctrlP','p',null,{ctrlKey:true});
    press('metaT','t',null,{metaKey:true});
    press('theme','t');press('themeBack','T');press('print','p');
    ['prev','turn','next'].forEach(function(id){
      var down=new MouseEvent('mousedown',{bubbles:true,cancelable:true});
      record('mousedown_'+id,{free:byId(id).dispatchEvent(down)});});
    // Selecting words. A drag over them ends in a click, and the words are still selected when it arrives.
    var pick=getSelection();
    function part(q){return shown()[0].querySelector(q);}
    function select(q){pick.selectAllChildren(part(q));}
    function unselect(){pick.removeAllRanges();}
    function click(name){shown()[0].click();record(name);}
    select('h2');click('dragFront');
    press('spaceSelected',' ');
    byId('turn').click();record('buttonSelected');
    // A double-click: its first click turns the card, then a word is selected and its second click arrives.
    unselect();shown()[0].click();select('h2');click('doubleClickFront');
    unselect();click('plainAfterSelection');
    select('.meaning');click('dragBack');
    unselect();shown()[0].click();select('.meaning');click('doubleClickBack');
    unselect();click('turnedBack');
    // From the heading into the card, as Shift+click does.
    var heading=document.querySelector('h1');
    pick.setBaseAndExtent(heading.firstChild,0,part('h2').firstChild,3);click('dragIntoCard');
    // Words selected outside the card, or only a space, do not stop a click.
    pick.selectAllChildren(heading);click('selectedElsewhere');
    pick.setBaseAndExtent(part('h2').firstChild,3,part('h2').firstChild,4);click('blankSelected');
    unselect();
  }
  // The filter buttons. Each run ends on card 1 of all the cards.
  var filters=[].slice.call(document.querySelectorAll('#filter button'));
  layout.filters=filters.map(function(b){return b.textContent;});
  layout.filter=filters.length?getComputedStyle(byId('filter')).display:null;
  function choose(type){filters.forEach(function(b){if(b.dataset.type===type)b.click();});}
  function recordFilter(name){record(name,{pressed:filters.filter(function(b){
    return b.getAttribute('aria-pressed')==='true';}).map(function(b){return b.dataset.type;})});}
  if(layout.js&&filters.length){
    key('End');key(' ');choose('idiom');recordFilter('filterKeeps');
    key('Home');recordFilter('filterHome');key('ArrowLeft');recordFilter('filterAtStart');
    key('End');key('ArrowRight');recordFilter('filterAtEnd');
    choose('phrasal verb');recordFilter('filterMoves');
    choose('');recordFilter('filterAll');
    var hold=new MouseEvent('mousedown',{bubbles:true,cancelable:true});
    record('mousedown_filter',{free:filters[1].dispatchEvent(hold)});
  }
  if(layout.js){key(' ');layout.turnedFaces=measureFaces();}
  if(layout.js&&filters.length){choose('idiom');layout.idiomFaces=measureFaces();}
  layout.delays=delays;
  byId('probe').textContent=JSON.stringify({steps:steps,layout:layout});
})();</script></body>"""

LONG = ("The application keeps a copy of each answer so that it can reply quickly without asking the slower "
        "database again, and this only works when data is read far more often than it is written. ")


def entry(expression: str, kind: str, **over) -> dict:
    return {"expression": expression, "type": kind, "meaning": "To do something.",
            "in_chapter": f"We **{expression}** here.", "example": f"They **{expression}** there.", **over}


# The page shows the phrasal verbs first, so these cards are in page order. Card 3 is much longer than the others.
SPEC = {
    "book": {"title": "Book", "chapter_number": 4, "chapter_title": "Chapter", "source": "chapter.md"},
    "cards": [entry("set up", "phrasal verb"), entry("fall back on", "phrasal verb"),
              entry("pile up", "phrasal verb", note=LONG * 3, meaning=LONG, example=LONG + "x" * 60),
              entry("cut corners", "idiom"), entry("at stake", "idiom")],
}


# One card of each type, with a long fact. A page with one type has no filter.
MIXED = {"book": SPEC["book"], "cards": [
    {"type": "fact", "question": LONG, "answer": LONG, "in_chapter": LONG, "note": LONG},
    {"type": "definition", "expression": "time-to-live", "meaning": "A fixed time.", "in_chapter": "a time-to-live"},
    entry("cut corners", "idiom"), entry("set up", "phrasal verb")]}
ONE_TYPE = {"book": SPEC["book"], "cards": [entry(f"set up {n}", "phrasal verb") for n in range(5)]}


def measure(folder: Path, window: str, hash_: str = "", paper: bool = False, script: bool = True,
            flags: tuple = (), spec: dict = SPEC) -> dict:
    """Render the spec, open it in a window of this size, and return what the probe recorded."""
    folder.mkdir()
    (folder / "x.cards.json").write_text(json.dumps(spec), encoding="utf-8")
    subprocess.run([sys.executable, str(SCRIPT), str(folder / "x.cards.json")], check=True, capture_output=True)
    page = (folder / "x.html").read_text(encoding="utf-8")
    if not script:
        page, removed = re.subn(r"<script>.*?</script>", "", page, flags=re.S)
        assert removed == 1, "the page should have exactly one script"
    page = page.replace("</body>", PROBE)
    if paper:
        page = page.replace("@media print{", "@media all{")
    (folder / "x.html").write_text(page, encoding="utf-8")
    done = subprocess.run(
        [CHROME, "--headless=new", "--no-first-run", f"--user-data-dir={folder / 'profile'}",
         *(["--no-sandbox"] if os.environ.get("CI") else []),
         f"--window-size={window}", *flags, "--dump-dom", (folder / "x.html").as_uri() + hash_],
        capture_output=True, text=True, timeout=60)
    found = re.search(r'<pre id="probe">(.+?)</pre>', done.stdout, re.S)
    assert found, f"Chrome gave no measurements: {done.stderr[-2000:]}"
    return json.loads(html.unescape(found.group(1)))


@unittest.skipUnless(CHROME, "needs Google Chrome or Chromium")
class CardPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = {"normal": {"window": "1200,900"}, "third": {"window": "1200,900", "hash_": "#3"},
                "beyond": {"window": "1200,900", "hash_": "#99"}, "narrow": {"window": "500,800", "hash_": "#3"},
                "print": {"window": "800,1000", "paper": True}, "noscript": {"window": "1200,900", "script": False},
                "mixed": {"window": "500,800", "hash_": "#4", "spec": MIXED},
                "one type": {"window": "1200,900", "spec": ONE_TYPE},
                "reduced": {"window": "1200,900", "flags": ("--force-prefers-reduced-motion",)}}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, ThreadPoolExecutor() as pool:
            started = {name: pool.submit(measure, Path(d) / name, **run) for name, run in runs.items()}
            cls.runs = {name: job.result() for name, job in started.items()}

    def step(self, name: str, run: str = "normal") -> dict:
        return self.runs[run]["steps"][name]

    def assert_card(self, name: str, number: int, back: bool = False, run: str = "normal"):
        step = self.step(name, run)
        self.assertEqual((step["shown"], step["count"], step["flipped"]), ([number], f"{number} / 5", back), name)
        self.assertEqual(step["facing"], ["back" if back else "front"], name)

    def test_it_starts_on_the_front_of_card_1(self):
        self.assert_card("start", 1)

    def test_space_and_enter_turn_the_card_and_turn_it_back(self):
        for name, back in (("space", True), ("spaceAgain", False), ("enter", True), ("enterAgain", False)):
            self.assert_card(name, 1, back)
            self.assertFalse(self.step(name)["free"], f"{name}: the page should not also scroll")

    def test_a_click_turns_the_card(self):
        self.assert_card("click", 1, True)

    def test_selecting_words_does_not_turn_the_card(self):
        self.assert_card("dragFront", 1)
        self.assert_card("dragBack", 1, True)
        self.assert_card("dragIntoCard", 1)

    def test_a_double_click_ends_on_the_side_with_the_selected_word(self):
        self.assert_card("doubleClickFront", 1)
        self.assert_card("doubleClickBack", 1, True)

    def test_space_and_the_turn_button_still_turn_a_card_with_selected_words(self):
        self.assert_card("spaceSelected", 1, True)
        self.assert_card("buttonSelected", 1)

    def test_a_click_turns_the_card_when_no_words_on_it_are_selected(self):
        self.assert_card("plainAfterSelection", 1, True)
        self.assert_card("turnedBack", 1)
        self.assert_card("selectedElsewhere", 1, True)
        self.assert_card("blankSelected", 1)

    def test_a_click_starts_its_turn_late_so_a_double_click_hits_the_same_side(self):
        # A key turns at once. Without motion, the card still waits, then turns in one step.
        for run in ("normal", "reduced"):
            self.assertEqual(self.runs[run]["layout"]["delays"], {"click": "0.2s", "key": "0s"}, run)

    def test_moving_always_shows_the_front(self):
        self.assert_card("next", 2)
        self.assert_card("turned", 2, True)
        self.assert_card("previous", 1)
        self.assert_card("pageDown", 2)
        self.assert_card("pageUp", 1)

    def test_it_stops_at_both_ends_and_home_and_end_work(self):
        for name, number in (("atStart", 1), ("end", 5), ("atEnd", 5), ("home", 1)):
            self.assert_card(name, number)

    def test_the_buttons_work(self):
        self.assert_card("nextButton", 2)
        self.assert_card("prevButton", 1)
        self.assert_card("turnButton", 1, True)
        self.assert_card("turnButtonAgain", 1)

    def test_a_focused_button_or_introduction_is_left_to_the_browser(self):
        # The browser turns Space and Enter on a button into a click. Turning here too would turn twice.
        for name in ("spaceOnButton", "enterOnButton", "spaceOnIntro"):
            self.assert_card(name, 1)
            self.assertTrue(self.step(name)["free"], name)

    def test_shortcuts_of_the_browser_are_left_alone(self):
        for name in ("altLeft", "ctrlP", "metaT"):
            self.assert_card(name, 1)
            self.assertEqual((self.step(name)["free"], self.step(name)["printed"], self.step(name)["theme"]),
                             (True, 0, "dark"), name)

    def test_a_mouse_click_on_a_button_does_not_take_the_focus(self):
        # Otherwise Space after a click on "next" would move again instead of turning the card.
        for button in ("prev", "turn", "next", "filter"):
            self.assertFalse(self.step(f"mousedown_{button}")["free"], button)

    def test_the_address_follows_the_card(self):
        self.assertEqual(self.step("end")["hash"], "#5")
        self.assertEqual(self.step("home")["hash"], "#1")

    def test_a_number_in_the_address_opens_that_card(self):
        self.assert_card("start", 3, run="third")
        self.assert_card("start", 5, run="beyond")

    def test_the_face_that_is_turned_away_is_hidden_from_screen_readers(self):
        front = self.step("start")
        self.assertEqual((front["frontHidden"], front["backHidden"]), (None, "true"))
        back = self.step("space")
        self.assertEqual((back["frontHidden"], back["backHidden"]), ("true", None))

    def test_t_switches_the_theme_and_p_prints(self):
        self.assertEqual(self.step("start")["theme"], "dark")
        self.assertEqual(self.step("theme")["theme"], "light")
        self.assertEqual(self.step("themeBack")["theme"], "dark")
        self.assertEqual(self.step("print")["printed"], 1)

    def test_the_back_of_a_card_that_is_not_turned_is_out_of_sight(self):
        [faces] = self.runs["third"]["layout"]["faces"]
        self.assertEqual(faces["front"]["transform"], "none")
        self.assertNotEqual(faces["back"]["transform"], "none")
        self.assertEqual(faces["back"]["backface"], "hidden")

    def test_no_text_is_cut_off_and_nothing_scrolls_sideways(self):
        for name in ("third", "narrow", "mixed", "print", "noscript"):
            layout = self.runs[name]["layout"]
            self.assertLessEqual(layout["cut"], 0, name)
            self.assertLessEqual(layout["sideways"], 0, name)

    def test_the_card_is_as_tall_as_its_longer_side(self):
        [faces] = self.runs["third"]["layout"]["faces"]
        for side in ("front", "back"):
            height = faces[side]["box"]["bottom"] - faces[side]["box"]["top"]
            self.assertAlmostEqual(height, faces["card"]["bottom"] - faces["card"]["top"], delta=4, msg=side)

    def test_text_is_at_least_16px(self):
        for name, run in self.runs.items():
            self.assertGreaterEqual(run["layout"]["smallest"], 16, name)

    def assert_both_sides_of_every_card(self, run: str, measured: str = "faces"):
        faces = self.runs[run]["layout"][measured]
        self.assertEqual(len(faces), 5, run)
        for n, pair in enumerate(faces, start=1):
            front, back = pair["front"], pair["back"]
            for side in (front, back):
                self.assertEqual((side["visibility"], side["transform"], side["backface"]),
                                 ("visible", "none", "visible"), f"{run}, card {n}")
                self.assertNotEqual(side["display"], "none", f"{run}, card {n}")
            self.assertGreaterEqual(back["box"]["top"], front["box"]["bottom"] - 1, f"{run}, card {n}: overlap")

    def test_print_shows_both_sides_of_every_card_and_no_buttons(self):
        self.assert_both_sides_of_every_card("print")
        self.assertEqual(self.runs["print"]["layout"]["nav"], "none")

    def test_print_shows_both_sides_of_a_card_that_is_turned(self):
        self.assert_both_sides_of_every_card("print", "turnedFaces")

    def test_without_the_script_both_sides_of_every_card_show(self):
        self.assertFalse(self.runs["noscript"]["layout"]["js"])
        self.assert_both_sides_of_every_card("noscript")
        self.assertEqual(self.runs["noscript"]["layout"]["nav"], "none")

    def assert_filtered(self, name: str, number: int, count: str, type_: str):
        step = self.step(name)
        self.assertEqual((step["shown"], step["count"], step["hash"], step["pressed"], step["facing"]),
                         ([number], count, f"#{number}", [type_], ["front"]), name)

    def test_the_filter_shows_one_type_and_keeps_the_numbers_of_the_page(self):
        # Cards 1-3 are phrasal verbs, and 4 and 5 are idioms.
        self.assert_filtered("filterKeeps", 5, "2 / 2", "idiom")
        self.assert_filtered("filterHome", 4, "1 / 2", "idiom")
        self.assert_filtered("filterAtStart", 4, "1 / 2", "idiom")
        self.assert_filtered("filterAtEnd", 5, "2 / 2", "idiom")
        self.assert_filtered("filterMoves", 1, "1 / 3", "phrasal verb")
        self.assert_filtered("filterAll", 1, "1 / 5", "")

    def test_the_filter_has_a_button_for_each_type_on_the_page(self):
        self.assertEqual(self.runs["normal"]["layout"]["filters"], ["All (5)", "Phrasal verbs (3)", "Idioms (2)"])
        self.assertEqual(self.runs["mixed"]["layout"]["filters"],
                         ["All (4)", "Phrasal verbs (1)", "Idioms (1)", "Definitions (1)", "Facts (1)"])
        self.assertEqual(self.runs["one type"]["layout"]["filters"], [])

    def test_print_shows_only_the_chosen_type_and_no_filter(self):
        layout = self.runs["print"]["layout"]
        self.assertEqual((len(layout["turnedFaces"]), len(layout["idiomFaces"]), layout["filter"]), (5, 2, "none"))

    def test_without_the_script_there_is_no_filter(self):
        self.assertEqual(self.runs["noscript"]["layout"]["filter"], "none")


if __name__ == "__main__":
    unittest.main()
