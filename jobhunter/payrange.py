"""The pay range control: a two-handle slider from $0 to $300,000 a year, plus a box for each end.

Drag either handle, or type an amount in Minimum or Maximum ("72500", "72,500", "$72.5k"). Once the box holds a
valid amount, the slider jumps to it. A blank Maximum, or the handle at the far right, means no maximum.
The same checks run in the browser and again on the server, so a bad amount is never saved.
"""
import re

PAY_RANGE_CSS = """
.payrange{flex:1 1 100%;display:grid;gap:6px;min-width:0}
.pr-track{position:relative;height:30px}
.pr-track::before{content:"";position:absolute;left:0;right:0;top:13px;height:4px;border-radius:2px;background:var(--line)}
.pr-fill{position:absolute;top:13px;height:4px;border-radius:2px;background:var(--acc)}
.pr-track input[type=range]{position:absolute;left:0;top:0;width:100%;height:30px;margin:0;padding:0;background:none;border:0;
  pointer-events:none;-webkit-appearance:none;appearance:none;accent-color:var(--acc)}
.pr-track input[type=range]::-webkit-slider-runnable-track{background:none;height:30px;border:0}
.pr-track input[type=range]::-moz-range-track{background:none;border:0}
.pr-track input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;pointer-events:auto;width:20px;height:20px;margin-top:5px;
  border-radius:50%;background:var(--acc);border:3px solid var(--card);box-shadow:0 0 0 1px var(--acc);cursor:pointer}
.pr-track input[type=range]::-moz-range-thumb{pointer-events:auto;width:16px;height:16px;border-radius:50%;background:var(--acc);
  border:3px solid var(--card);box-shadow:0 0 0 1px var(--acc);cursor:pointer}
.pr-track input[type=range]:focus{outline:none}
.pr-track input[type=range]:focus-visible::-webkit-slider-thumb{box-shadow:0 0 0 3px var(--acc)}
.pr-track input[type=range]:focus-visible::-moz-range-thumb{box-shadow:0 0 0 3px var(--acc)}
.pr-ends{display:flex;justify-content:space-between;font-size:12px;color:var(--mute);margin-top:-4px}
.pr-boxes{display:flex;gap:8px 14px;align-items:center;flex-wrap:wrap}
.pr-boxes label{display:flex;gap:6px;align-items:center;margin:0;color:var(--ink);font-size:14px}
.pr-boxes input.pr-box{width:120px;padding:6px 8px;font:inherit;font-variant-numeric:tabular-nums;border:1px solid var(--line);
  border-radius:6px;background:var(--bg);color:var(--ink)}
.pr-boxes input.pr-box[aria-invalid=true]{border-color:var(--warn);box-shadow:0 0 0 1px var(--warn)}
.pr-err{color:var(--warn);font-size:13px;min-height:0}
.pr-err:empty{display:none}
"""

# Drag either handle, or type an amount ("72500", "72,500", "$72.5k") in a box: once it's a valid amount
# the slider jumps to it. A blank Maximum (or the handle at the far right) means no maximum.
PAY_RANGE_JS = r"""<script>(function(){document.querySelectorAll('.payrange').forEach(function(box){
var lo=box.querySelector('.pr-lo'),hi=box.querySelector('.pr-hi'),tlo=box.querySelector('.pr-tlo'),thi=box.querySelector('.pr-thi'),
fill=box.querySelector('.pr-fill'),err=box.querySelector('.pr-err'),MAX=+lo.max,form=box.closest('form');
function fmt(v){return '$'+v.toLocaleString('en-US')}
function parse(s){s=String(s||'').trim().toLowerCase().replace(/[$,\s]/g,'').replace(/usd$/,'');if(s==='')return null;
 var k=/k$/.test(s);if(k)s=s.slice(0,-1);if(!/^\d+(\.\d+)?$/.test(s))return NaN;return Math.round(parseFloat(s)*(k?1000:1));}
function paint(){var a=+lo.value,b=+hi.value;fill.style.left=(a/MAX*100)+'%';fill.style.right=(100-b/MAX*100)+'%';
 lo.setAttribute('aria-valuetext',a?fmt(a):'Any pay');hi.setAttribute('aria-valuetext',b>=MAX?'No maximum':fmt(b));
 lo.style.zIndex=a>MAX-10000?3:1;}
function problem(){var a=parse(tlo.value),b=parse(thi.value);if(a===null)a=0;
 if(isNaN(a)||a>MAX)return [tlo,'Minimum has to be an amount from $0 to $300,000, like 70000 or 70k.'];
 if(b!==null&&(isNaN(b)||b>MAX))return [thi,'Maximum has to be an amount up to $300,000, like 90000 or 90k. Leave it blank for no maximum.'];
 if(b===0)return [thi,'Maximum can\'t be $0. Leave it blank for no maximum.'];
 if(b!==null&&b<a)return [thi,'Maximum has to be at least the minimum ('+fmt(a)+').'];
 return [null,'',a,b];}
function show(p){[tlo,thi].forEach(function(t){t.setAttribute('aria-invalid',p[0]===t?'true':'false')});err.textContent=p[1];}
function jump(){var p=problem();if(p[0])return p;lo.value=p[2];hi.value=p[3]===null?MAX:p[3];paint();show(p);return p;}
function fromSlider(e){var a=+lo.value,b=+hi.value;if(a>b){if(e.target===lo)lo.value=a=b;else hi.value=b=a;}
 tlo.value=a.toLocaleString('en-US');thi.value=b>=MAX?'':b.toLocaleString('en-US');paint();show([null,'']);}
lo.addEventListener('input',fromSlider);hi.addEventListener('input',fromSlider);
[tlo,thi].forEach(function(t){t.addEventListener('input',function(){var p=jump();if(!p[0])show(p);else if(t.getAttribute('aria-invalid')==='true')show(p);});
 t.addEventListener('change',function(){show(jump());});
 t.addEventListener('keydown',function(e){if(e.key==='Enter'){var p=jump();show(p);if(p[0]){e.preventDefault();p[0].focus();}}});});
if(form)form.addEventListener('submit',function(e){var p=jump();show(p);if(p[0]){e.preventDefault();p[0].focus();}});
paint();});})();</script>"""


def pay_range_html(lo, hi, pay_max, lo_name="pay_min", hi_name="pay_max", id_prefix="pay"):
    """Two-handle slider from $0 to pay_max plus a type-in box for each end. hi=0 means no maximum."""
    hi_val = hi if hi else pay_max
    return (f'<div class="payrange"><div class="pr-track"><div class="pr-fill" style="left:{lo / pay_max * 100:.2f}%;'
            f'right:{100 - hi_val / pay_max * 100:.2f}%"></div>'
            f'<input type="range" class="pr-lo" min="0" max="{pay_max}" step="1000" value="{lo}" aria-label="Minimum yearly pay">'
            f'<input type="range" class="pr-hi" min="0" max="{pay_max}" step="1000" value="{hi_val}" aria-label="Maximum yearly pay"></div>'
            f'<div class="pr-ends" aria-hidden="true"><span>$0</span><span>${pay_max // 1000}k+</span></div>'
            f'<div class="pr-boxes"><label for="{id_prefix}-min">Minimum $<input class="pr-box pr-tlo" type="text" '
            f'inputmode="numeric" autocomplete="off" id="{id_prefix}-min" name="{lo_name}" value="{lo:,}"></label>'
            f'<label for="{id_prefix}-max">Maximum $<input class="pr-box pr-thi" type="text" inputmode="numeric" autocomplete="off" '
            f'id="{id_prefix}-max" name="{hi_name}" placeholder="No max" value="{f"{hi:,}" if hi else ""}"></label>'
            '<!--BUTTON--></div><div class="pr-err" role="alert"></div></div>')


def parse_pay(text, pay_max):
    """Read a typed amount like "72500", "72,500", "$72.5k". Blank -> None. Raises ValueError when it isn't one."""
    s = re.sub(r"[$,\s]", "", str(text or "")).lower()
    s = re.sub(r"usd$", "", s)
    if not s:
        return None
    k = s.endswith("k")
    if k:
        s = s[:-1]
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        raise ValueError(f"“{text}” isn't an amount")
    v = round(float(s) * (1000 if k else 1))
    if v > pay_max:
        raise ValueError(f"{text} is over the ${pay_max:,} limit")
    return v


def read_pay_range(lo_text, hi_text, pay_max):
    """Validate the two boxes. Returns (min, max) where max 0 means no maximum."""
    lo = parse_pay(lo_text, pay_max) or 0
    hi = parse_pay(hi_text, pay_max)
    if hi == 0:
        raise ValueError("the maximum can't be $0 (leave it blank for no maximum)")
    if hi is not None and hi < lo:
        raise ValueError(f"the maximum (${hi:,}) is below the minimum (${lo:,})")
    return lo, (0 if hi is None or hi >= pay_max else hi)
