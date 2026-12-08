"""Generate Truestead design tokens (DTCG 2025.10) and their exports.

Writes into <repo>/design-system/tokens/: tokens.json, theme.css, tailwind.css, figma-variables.json,
and the contrast table docs/brand/contrast-table.md. Run from the repository root:

    python design-system/tools/build_tokens.py            # regenerate the files
    python design-system/tools/build_tokens.py --check    # fail if the committed files differ

Layering rules enforced: every alias resolves, semantic colours hold no raw values and reference
primitives, component tokens reference semantic tokens, and every listed text/background pair meets
its WCAG contrast ratio in both themes.
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ALIAS = re.compile(r"^\{([^}]+)\}$")


def build_tokens():
    """Return the token tree (primitive, semantic, component layers)."""

    # ---------------------------------------------------------------- primitives
    RAMPS = {
        "teal":  {"50":"#EDF7F5","100":"#D2EDE8","200":"#A6DAD2","300":"#6FC0B5","400":"#3DA295","500":"#1E8477","600":"#156A60","700":"#12564F","800":"#114641","900":"#0E3935","950":"#07211F"},
        "amber": {"50":"#FFF7EB","100":"#FDEACB","200":"#FAD48F","300":"#F5B952","400":"#EE9C2A","500":"#D97E12","600":"#B6600C","700":"#91470E","800":"#753911","900":"#612F12","950":"#381705"},
        "stone": {"0":"#FFFFFF","50":"#F7F6F3","100":"#EFEDE8","200":"#E2DFD8","300":"#CCC8BE","400":"#A6A094","500":"#736E63","600":"#5C5850","700":"#47443E","800":"#33312C","900":"#24221F","950":"#171614"},
        "green": {"50":"#EEFAF2","100":"#D3F2DE","200":"#A6E3BC","300":"#6FCB93","400":"#3DAE6B","500":"#1F9152","600":"#167641","700":"#145F36","800":"#134C2D","900":"#113E26","950":"#072314"},
        "red":   {"50":"#FEF3F2","100":"#FDE2DF","200":"#FBC6C0","300":"#F59C93","400":"#EB6B5F","500":"#D94636","600":"#B9352A","700":"#992C24","800":"#7E2722","900":"#682420","950":"#3A0F0C"},
        "blue":  {"50":"#EFF5FF","100":"#DCE8FD","200":"#BDD4FB","300":"#8FB6F7","400":"#5D92F0","500":"#3A70E0","600":"#2856C4","700":"#22459E","800":"#213C80","900":"#1F3567","950":"#141F3D"},
    }
    DATA = {  # categorical chart series, validated with the dataviz validator (adjacent pairs; first 3 all-pairs)
        "light": {"1":"#00897B","2":"#D97E12","3":"#3A70E0","4":"#D55181","5":"#6250D6"},
        "dark":  {"1":"#1BA391","2":"#D07A16","3":"#5D92F0","4":"#D55181","5":"#9085E9"},
    }

    def color_value(hexs, alpha=None):
        h = hexs.lstrip("#")
        comps = [round(int(h[i:i+2], 16) / 255, 4) for i in (0, 2, 4)]
        v = {"colorSpace": "srgb", "components": comps, "hex": "#" + h.upper()}
        if alpha is not None:
            v["alpha"] = alpha
        return v

    def px(n): return {"value": n, "unit": "px"}
    def ms(n): return {"value": n, "unit": "ms"}

    tokens = {
        "$description": "Truestead design tokens. Format: W3C Design Tokens Community Group 2025.10. Layers: primitive -> semantic -> component. Dark-mode values live in $extensions['org.truestead.modes'].dark on semantic tokens.",
    }

    prim = {"color": {"$type": "color"}}
    for ramp, steps in RAMPS.items():
        prim["color"][ramp] = {k: {"$value": color_value(v)} for k, v in steps.items()}
    prim["color"]["data"] = {mode: {k: {"$value": color_value(v)} for k, v in s.items()} for mode, s in DATA.items()}
    prim["color"]["scrim"] = {"$value": color_value("#171614", 0.6), "$description": "Overlay behind dialogs and drawers"}

    prim["space"] = {"$type": "dimension", **{k: {"$value": px(v)} for k, v in
        {"0":0,"0-5":2,"1":4,"1-5":6,"2":8,"3":12,"4":16,"5":20,"6":24,"8":32,"10":40,"12":48,"16":64,"20":80,"24":96}.items()}}
    prim["radius"] = {"$type": "dimension", **{k: {"$value": px(v)} for k, v in
        {"none":0,"xs":2,"sm":4,"md":6,"lg":8,"xl":12,"2xl":16,"full":9999}.items()}}
    prim["border-width"] = {"$type": "dimension", "1": {"$value": px(1)}, "2": {"$value": px(2)}}
    prim["font-family"] = {"$type": "fontFamily",
        "sans": {"$value": ["IBM Plex Sans", "IBM Plex Sans Devanagari", "Noto Sans Devanagari", "Noto Sans Gurmukhi", "Noto Naskh Arabic", "Noto Nastaliq Urdu", "system-ui", "sans-serif"]},
        "serif": {"$value": ["Source Serif 4 Variable", "Source Serif 4", "Georgia", "serif"]},
        "mono": {"$value": ["IBM Plex Mono", "ui-monospace", "monospace"]}}
    prim["font-size"] = {"$type": "dimension", **{k: {"$value": px(v)} for k, v in
        {"12":12,"14":14,"16":16,"18":18,"20":20,"24":24,"30":30,"36":36,"48":48}.items()}}
    prim["font-weight"] = {"$type": "fontWeight", "regular": {"$value": 400}, "medium": {"$value": 500}, "semibold": {"$value": 600}, "bold": {"$value": 700}}
    prim["line-height"] = {"$type": "number", "tight": {"$value": 1.2}, "snug": {"$value": 1.333}, "normal": {"$value": 1.5}, "relaxed": {"$value": 1.625}}
    prim["letter-spacing"] = {"$type": "dimension", "tight": {"$value": px(-0.2)}, "normal": {"$value": px(0)}, "wide": {"$value": px(0.2)}}
    prim["duration"] = {"$type": "duration", **{k: {"$value": ms(v)} for k, v in
        {"0":0,"100":100,"150":150,"200":200,"300":300,"400":400}.items()}}
    prim["easing"] = {"$type": "cubicBezier",
        "standard": {"$value": [0.2, 0, 0, 1]}, "decelerate": {"$value": [0, 0, 0, 1]},
        "accelerate": {"$value": [0.3, 0, 1, 1]}, "linear": {"$value": [0, 0, 1, 1]}}
    prim["opacity"] = {"$type": "number", "disabled": {"$value": 0.5}, "scrim": {"$value": 0.6}, "hover-overlay": {"$value": 0.08}}
    prim["z-index"] = {"$type": "number", **{k: {"$value": v} for k, v in
        {"base":0,"raised":10,"dropdown":1000,"sticky":1100,"overlay":1300,"modal":1400,"popover":1500,"toast":1600,"tooltip":1700}.items()}}
    prim["breakpoint"] = {"$type": "dimension", **{k: {"$value": px(v)} for k, v in
        {"sm":640,"md":768,"lg":1024,"xl":1280,"2xl":1536}.items()}}
    prim["shadow"] = {"$type": "shadow",
        "sm": {"$value": {"color": color_value("#171614", 0.08), "offsetX": px(0), "offsetY": px(1), "blur": px(2), "spread": px(0)}},
        "md": {"$value": {"color": color_value("#171614", 0.12), "offsetX": px(0), "offsetY": px(4), "blur": px(12), "spread": px(-2)}},
        "lg": {"$value": {"color": color_value("#171614", 0.18), "offsetX": px(0), "offsetY": px(12), "blur": px(32), "spread": px(-4)}}}
    tokens["primitive"] = prim

    # ---------------------------------------------------------------- semantic colours: (light, dark, description)
    S = {
     "bg": {
      "canvas": ("stone.50", "stone.950", "Page background"),
      "surface": ("stone.0", "stone.900", "Cards, tables, inputs"),
      "surface-raised": ("stone.0", "stone.800", "Popovers, menus, dialogs"),
      "surface-sunken": ("stone.100", "stone.950", "Wells, code, table header"),
      "hover": ("stone.100", "stone.800", "Row and item hover"),
      "selected": ("teal.50", "teal.950", "Selected row or nav item"),
      "inverse": ("stone.900", "stone.100", "Tooltip background"),
     },
     "text": {
      "primary": ("stone.900", "stone.50", "Body text and figures"),
      "secondary": ("stone.600", "stone.300", "Supporting text, labels"),
      "muted": ("stone.500", "stone.400", "Hints, timestamps, placeholders"),
      "disabled": ("stone.400", "stone.600", "Disabled controls (exempt from contrast)"),
      "inverse": ("stone.50", "stone.900", "Text on inverse background"),
      "link": ("teal.700", "teal.300", "Links and text buttons"),
      "link-hover": ("teal.800", "teal.200", "Link hover"),
      "on-primary": ("stone.0", "teal.950", "Text on primary action"),
      "on-danger": ("stone.0", "red.950", "Text on danger action"),
      "accent": ("amber.700", "amber.300", "Small brand highlights, never body text"),
     },
     "border": {
      "subtle": ("stone.200", "stone.800", "Dividers (decorative)"),
      "default": ("stone.300", "stone.700", "Card and table borders (decorative)"),
      "input": ("stone.500", "stone.400", "Form control boundaries (>= 3:1)"),
      "focus": ("teal.600", "teal.300", "Focus ring (>= 3:1)"),
     },
     "action": {
      "primary": ("teal.700", "teal.300", "Primary button"),
      "primary-hover": ("teal.800", "teal.200", ""),
      "primary-active": ("teal.900", "teal.100", ""),
      "secondary": ("stone.0", "stone.800", "Secondary button"),
      "secondary-hover": ("stone.100", "stone.700", ""),
      "danger": ("red.600", "red.300", "Destructive button"),
      "danger-hover": ("red.700", "red.200", ""),
     },
     "status": {},
     "fact": {},
     "money": {
      "inflow": ("green.700", "green.300", "Money in: always with a + sign"),
      "outflow": ("stone.900", "stone.50", "Money out: default text with a − sign, never red"),
      "unknown": ("stone.500", "stone.400", "Unknown amounts, shown as the word Unknown"),
     },
     "data": {
      **{f"series-{i}": (f"data.light.{i}", f"data.dark.{i}", "Chart series, fixed order") for i in range(1, 6)},
      "grid": ("stone.200", "stone.800", "Chart gridlines"),
      "axis": ("stone.500", "stone.400", "Chart axis and tick labels"),
     },
    }
    for name, ramp in (("success", "green"), ("warning", "amber"), ("danger", "red"), ("info", "blue")):
        fg = ("700", "200") if name != "warning" else ("800", "200")
        S["status"][name] = {
            "fg": (f"{ramp}.{fg[0]}", f"{ramp}.{fg[1]}", ""),
            "bg": (f"{ramp}.50", f"{ramp}.950", ""),
            "border": (f"{ramp}.200", f"{ramp}.800", ""),
            "icon": (f"{ramp}.600", f"{ramp}.300", ""),
        }
    FACT = {"verified": "success", "derived": "info", "inferred": "warning"}
    for f, st in FACT.items():
        S["fact"][f] = {k: v for k, v in S["status"][st].items()}
    S["fact"]["unknown"] = {"fg": ("stone.600", "stone.300", ""), "bg": ("stone.100", "stone.800", ""),
                            "border": ("stone.500", "stone.400", "Dashed"), "icon": ("stone.500", "stone.400", "")}

    def ref(p): return "{primitive.color." + p + "}"

    def sem_color_tree(node):
        out = {}
        for k, v in node.items():
            if isinstance(v, tuple):
                light, dark, desc = v
                t = {"$value": ref(light), "$extensions": {"org.truestead.modes": {"dark": ref(dark)}}}
                if desc: t["$description"] = desc
                out[k] = t
            else:
                out[k] = sem_color_tree(v)
        return out

    sem = {"color": {"$type": "color", **sem_color_tree(S)}}
    sem["color"]["scrim"] = {"$value": "{primitive.color.scrim}", "$extensions": {"org.truestead.modes": {"dark": "{primitive.color.scrim}"}}}

    def typo(fam, size, weight, lh, ls="normal"):
        return {"$value": {"fontFamily": "{primitive.font-family.%s}" % fam, "fontSize": "{primitive.font-size.%s}" % size,
                           "fontWeight": "{primitive.font-weight.%s}" % weight, "lineHeight": "{primitive.line-height.%s}" % lh,
                           "letterSpacing": "{primitive.letter-spacing.%s}" % ls}}
    sem["typography"] = {"$type": "typography",
        "display": typo("serif", "36", "semibold", "tight", "tight"),
        "heading-1": typo("serif", "30", "semibold", "tight", "tight"),
        "heading-2": typo("sans", "24", "semibold", "snug"),
        "heading-3": typo("sans", "20", "semibold", "snug"),
        "body-lg": typo("sans", "18", "regular", "normal"),
        "body": typo("sans", "16", "regular", "normal"),
        "body-sm": typo("sans", "14", "regular", "normal"),
        "label": typo("sans", "14", "medium", "normal"),
        "caption": typo("sans", "12", "regular", "snug", "wide"),
        "figure-hero": typo("sans", "36", "semibold", "tight", "tight"),
        "figure": typo("sans", "16", "medium", "normal"),
        "code": typo("mono", "14", "regular", "normal")}
    sem["space"] = {"$type": "dimension", **{k: {"$value": "{primitive.space.%s}" % v} for k, v in {
        "inset-xs": "1", "inset-sm": "2", "inset-md": "3", "inset-lg": "4", "inset-xl": "6",
        "stack-xs": "1", "stack-sm": "2", "stack-md": "4", "stack-lg": "6", "stack-xl": "8",
        "inline-xs": "1", "inline-sm": "2", "inline-md": "3", "inline-lg": "4",
        "gutter-mobile": "4", "gutter-tablet": "6", "gutter-desktop": "8"}.items()}}
    sem["radius"] = {"$type": "dimension", **{k: {"$value": "{primitive.radius.%s}" % v} for k, v in {
        "control": "md", "card": "lg", "dialog": "xl", "badge": "full", "tag": "sm"}.items()}}
    sem["elevation"] = {"$type": "shadow", **{k: {"$value": "{primitive.shadow.%s}" % v} for k, v in {
        "card": "sm", "popover": "md", "dialog": "lg"}.items()}}
    sem["motion"] = {
        "duration": {"$type": "duration", **{k: {"$value": "{primitive.duration.%s}" % v} for k, v in {
            "instant": "0", "fast": "100", "base": "150", "moderate": "200", "slow": "300", "deliberate": "400"}.items()}},
        "easing": {"$type": "cubicBezier", **{k: {"$value": "{primitive.easing.%s}" % v} for k, v in {
            "standard": "standard", "enter": "decelerate", "exit": "accelerate"}.items()}}}
    sem["focus"] = {"$type": "dimension", "ring-width": {"$value": "{primitive.border-width.2}"}, "ring-offset": {"$value": "{primitive.space.0-5}"}}
    prim["size"] = {"$type": "dimension", **{k: {"$value": px(v)} for k, v in
        {"32":32,"36":36,"40":40,"44":44,"48":48,"56":56,"256":256,"720":720,"1280":1280}.items()}}
    S_ = lambda k: {"$value": "{primitive.size.%s}" % k}
    sem["size"] = {"$type": "dimension",
        "control-comfortable": S_("40"), "control-compact": S_("32"),
        "touch-target-min": {**S_("44"), "$description": "Minimum on touch layouts (WCAG 2.5.8 needs 24px; we use 44px)"},
        "row-comfortable": S_("48"), "row-compact": S_("36"),
        "sidebar": S_("256"), "topbar": S_("56"), "content-max": S_("1280"), "reading-max": S_("720")}
    tokens["semantic"] = sem

    # ---------------------------------------------------------------- component tokens
    C = lambda p: "{semantic.%s}" % p
    tokens["component"] = {
     "button": {
      "primary": {"bg": {"$type": "color", "$value": C("color.action.primary")}, "bg-hover": {"$type": "color", "$value": C("color.action.primary-hover")},
                  "bg-active": {"$type": "color", "$value": C("color.action.primary-active")}, "fg": {"$type": "color", "$value": C("color.text.on-primary")}},
      "secondary": {"bg": {"$type": "color", "$value": C("color.action.secondary")}, "bg-hover": {"$type": "color", "$value": C("color.action.secondary-hover")},
                    "fg": {"$type": "color", "$value": C("color.text.primary")}, "border": {"$type": "color", "$value": C("color.border.input")}},
      "danger": {"bg": {"$type": "color", "$value": C("color.action.danger")}, "bg-hover": {"$type": "color", "$value": C("color.action.danger-hover")},
                 "fg": {"$type": "color", "$value": C("color.text.on-danger")}},
      "radius": {"$type": "dimension", "$value": C("radius.control")},
      "height": {"$type": "dimension", "$value": C("size.control-comfortable")},
      "height-compact": {"$type": "dimension", "$value": C("size.control-compact")},
     },
     "input": {"bg": {"$type": "color", "$value": C("color.bg.surface")}, "fg": {"$type": "color", "$value": C("color.text.primary")},
               "placeholder": {"$type": "color", "$value": C("color.text.muted")}, "border": {"$type": "color", "$value": C("color.border.input")},
               "border-focus": {"$type": "color", "$value": C("color.border.focus")}, "border-error": {"$type": "color", "$value": C("color.status.danger.icon")},
               "radius": {"$type": "dimension", "$value": C("radius.control")}, "height": {"$type": "dimension", "$value": C("size.control-comfortable")}},
     "card": {"bg": {"$type": "color", "$value": C("color.bg.surface")}, "border": {"$type": "color", "$value": C("color.border.subtle")},
              "radius": {"$type": "dimension", "$value": C("radius.card")}, "padding": {"$type": "dimension", "$value": C("space.inset-lg")},
              "shadow": {"$type": "shadow", "$value": C("elevation.card")}},
     "badge": {"radius": {"$type": "dimension", "$value": C("radius.badge")}, "padding-x": {"$type": "dimension", "$value": C("space.inline-sm")}},
     "table": {"header-bg": {"$type": "color", "$value": C("color.bg.surface-sunken")}, "row-hover": {"$type": "color", "$value": C("color.bg.hover")},
               "row-selected": {"$type": "color", "$value": C("color.bg.selected")}, "border": {"$type": "color", "$value": C("color.border.subtle")},
               "row-height": {"$type": "dimension", "$value": C("size.row-comfortable")}, "row-height-compact": {"$type": "dimension", "$value": C("size.row-compact")}},
     "dialog": {"bg": {"$type": "color", "$value": C("color.bg.surface-raised")}, "radius": {"$type": "dimension", "$value": C("radius.dialog")},
                "shadow": {"$type": "shadow", "$value": C("elevation.dialog")}, "scrim": {"$type": "color", "$value": C("color.scrim")}},
     "tooltip": {"bg": {"$type": "color", "$value": C("color.bg.inverse")}, "fg": {"$type": "color", "$value": C("color.text.inverse")},
                 "radius": {"$type": "dimension", "$value": C("radius.tag")}},
     "nav": {"sidebar-bg": {"$type": "color", "$value": C("color.bg.surface")}, "item-active-bg": {"$type": "color", "$value": C("color.bg.selected")},
             "item-active-fg": {"$type": "color", "$value": C("color.text.link")}, "sidebar-width": {"$type": "dimension", "$value": C("size.sidebar")},
             "topbar-height": {"$type": "dimension", "$value": C("size.topbar")}},
     "focus-ring": {"color": {"$type": "color", "$value": C("color.border.focus")}, "width": {"$type": "dimension", "$value": C("focus.ring-width")},
                    "offset": {"$type": "dimension", "$value": C("focus.ring-offset")}},
    }
    return tokens


def analyse(tokens):
    """Return (errors, all_tokens, resolve) for a token tree."""
    # ---------------------------------------------------------------- resolve + validate
    def get(path):
        node = tokens
        for p in path.split("."):
            if p not in node:
                raise KeyError(path)
            node = node[p]
        return node

    errors = []
    def resolve(v, mode="light", depth=0):
        if depth > 10: raise RuntimeError("alias loop")
        if isinstance(v, str):
            m = ALIAS.match(v)
            if m:
                t = get(m.group(1))
                val = t["$value"]
                if mode == "dark" and "$extensions" in t:
                    val = t["$extensions"]["org.truestead.modes"]["dark"]
                return resolve(val, mode, depth + 1)
            return v
        if isinstance(v, dict) and "colorSpace" not in v and "unit" not in v:
            return {k: resolve(x, mode, depth + 1) for k, x in v.items()}
        return v

    def walk(node, path=(), inherited=None):
        t = node.get("$type", inherited) if isinstance(node, dict) else inherited
        if isinstance(node, dict) and "$value" in node:
            yield ".".join(path), node, t
            return
        if isinstance(node, dict):
            for k, v in node.items():
                if k.startswith("$"): continue
                yield from walk(v, path + (k,), t)

    all_tokens = list(walk(tokens))
    for path, node, t in all_tokens:
        if t is None: errors.append(f"no $type: {path}")
        try:
            resolve(node["$value"]);
            if "$extensions" in node: resolve(node["$extensions"]["org.truestead.modes"]["dark"])
        except Exception as e:
            errors.append(f"bad alias in {path}: {e}")
        # layering rules
        vals = json.dumps(node.get("$value")) + json.dumps(node.get("$extensions", {}))
        if path.startswith("semantic.") and t in ("color",) and "#" in vals:
            errors.append(f"semantic colour has raw value: {path}")
        if path.startswith("component.") and "{semantic." not in vals:
            errors.append(f"component token does not reference semantic: {path}")
        if path.startswith("semantic.") and "{primitive." not in vals:
            errors.append(f"semantic token does not reference primitive: {path}")

    return errors, all_tokens, resolve


def render(tokens, all_tokens, resolve):
    """Return {filename: text} for the generated token files."""
    prim = tokens["primitive"]
    files = {}
    # ---------------------------------------------------------------- exports
    def css_name(path):
        return "--ts-" + path.replace("semantic.", "").replace("component.", "c-").replace("primitive.", "p-").replace(".", "-")

    def css_value(v, t):
        if isinstance(v, dict) and "colorSpace" in v:
            if "alpha" in v:
                r, g, b = (round(c * 255) for c in v["components"])
                return f"rgb({r} {g} {b} / {v['alpha']})"
            return v["hex"]
        if isinstance(v, dict) and "unit" in v:
            n = v["value"]
            if v["unit"] == "px" and t == "dimension" and n not in (0, 9999) and abs(n) >= 1:
                return f"{n/16:g}rem" if n % 1 == 0 else f"{n}px"
            return f"{n}{v['unit']}" if n != 0 else "0"
        if t == "cubicBezier": return "cubic-bezier(%s)" % ", ".join(str(x) for x in v)
        if t == "fontFamily": return ", ".join(f'"{f}"' if " " in f else f for f in v)
        if t == "shadow":
            c = css_value(v["color"], "color")
            return f"{css_value(v['offsetX'],'x')} {css_value(v['offsetY'],'x')} {css_value(v['blur'],'x')} {css_value(v['spread'],'x')} {c}"
        return str(v)

    light_lines, dark_lines = [], []
    for fam in ("sans", "serif", "mono"):
        light_lines.append(f"  --ts-font-{fam}: {css_value(prim['font-family'][fam]['$value'], 'fontFamily')};")
    for path, node, t in all_tokens:
        if not path.startswith(("semantic.", "component.")): continue
        if t == "typography": continue
        lv = css_value(resolve(node["$value"], "light"), t)
        light_lines.append(f"  {css_name(path)}: {lv};")
        if t == "color":
            src = node["$extensions"]["org.truestead.modes"]["dark"] if "$extensions" in node else node["$value"]
            dv = css_value(resolve(src, "dark"), t)
            if dv != lv:
                dark_lines.append(f"  {css_name(path)}: {dv};")

    typo_css = []
    for path, node, t in all_tokens:
        if t != "typography": continue
        v = resolve(node["$value"])
        cls = path.split(".")[-1]
        ff = css_value(v["fontFamily"], "fontFamily")
        typo_css.append(f".ts-text-{cls} {{ font-family: {ff}; font-size: {css_value(v['fontSize'],'dimension')}; "
                        f"font-weight: {v['fontWeight']}; line-height: {v['lineHeight']}; letter-spacing: {css_value(v['letterSpacing'],'x')}; }}")

    SHADCN = {  # shadcn/ui variable names -> Truestead tokens, so shadcn components inherit the brand
        "background": "color-bg-canvas", "foreground": "color-text-primary",
        "card": "color-bg-surface", "card-foreground": "color-text-primary",
        "popover": "color-bg-surface-raised", "popover-foreground": "color-text-primary",
        "primary": "color-action-primary", "primary-foreground": "color-text-on-primary",
        "secondary": "color-action-secondary", "secondary-foreground": "color-text-primary",
        "muted": "color-bg-surface-sunken", "muted-foreground": "color-text-secondary",
        "accent": "color-bg-hover", "accent-foreground": "color-text-primary",
        "destructive": "color-action-danger", "destructive-foreground": "color-text-on-danger",
        "border": "color-border-default", "input": "color-border-input", "ring": "color-border-focus",
        "radius": "radius-control",
        **{f"chart-{i}": f"color-data-series-{i}" for i in range(1, 6)},
    }
    shadcn_lines = [f"  --{k}: var(--ts-{v});" for k, v in SHADCN.items()]

    header = "/* Generated from tokens.json (DTCG 2025.10). Do not edit by hand. */\n"
    theme_css = header + f"""
:root {{
  color-scheme: light;
{chr(10).join(light_lines)}

  /* shadcn/ui aliases */
{chr(10).join(shadcn_lines)}
}}

/* Dark: follows the OS unless the user picked light */
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
{chr(10).join('  ' + l for l in dark_lines)}
  }}
}}

/* Dark: explicit user choice */
:root[data-theme="dark"] {{
  color-scheme: dark;
{chr(10).join(dark_lines)}
}}

@media (prefers-reduced-motion: reduce) {{
  :root {{
    --ts-motion-duration-fast: 0ms;
    --ts-motion-duration-base: 0ms;
    --ts-motion-duration-moderate: 0ms;
    --ts-motion-duration-slow: 0ms;
    --ts-motion-duration-deliberate: 0ms;
  }}
}}

/* Text styles */
{chr(10).join(typo_css)}
"""
    files["theme.css"] = theme_css

    # Tailwind v4: map utilities onto the runtime variables (theme switching stays in theme.css)
    tw = [header, '@import "./theme.css";\n', "@theme inline {"]
    def twc(name, var): tw.append(f"  --color-{name}: var(--ts-{var});")
    for k in ("canvas", "surface", "surface-raised", "surface-sunken", "hover", "selected", "inverse"):
        twc(k, f"color-bg-{k}")
    for k in ("primary", "secondary", "muted", "disabled", "inverse", "link", "link-hover", "on-primary", "on-danger", "accent"):
        twc(f"fg-{k}", f"color-text-{k}")
    for k in ("subtle", "default", "input", "focus"):
        twc(f"line-{k}", f"color-border-{k}")
    for k in ("primary", "primary-hover", "primary-active", "secondary", "secondary-hover", "danger", "danger-hover"):
        twc(f"action-{k}", f"color-action-{k}")
    for s in ("success", "warning", "danger", "info"):
        for p in ("fg", "bg", "border", "icon"):
            twc(f"{s}-{p}", f"color-status-{s}-{p}")
    for f in ("verified", "derived", "inferred", "unknown"):
        for p in ("fg", "bg", "border", "icon"):
            twc(f"fact-{f}-{p}", f"color-fact-{f}-{p}")
    for k in ("inflow", "outflow", "unknown"):
        twc(f"money-{k}", f"color-money-{k}")
    for i in range(1, 6):
        twc(f"series-{i}", f"color-data-series-{i}")
    twc("grid", "color-data-grid"); twc("axis", "color-data-axis"); twc("scrim", "color-scrim")
    tw += [
        '  --font-sans: "IBM Plex Sans", "IBM Plex Sans Devanagari", "Noto Sans Devanagari", "Noto Sans Gurmukhi", "Noto Naskh Arabic", "Noto Nastaliq Urdu", system-ui, sans-serif;',
        '  --font-serif: "Source Serif 4 Variable", "Source Serif 4", Georgia, serif;',
        '  --font-mono: "IBM Plex Mono", ui-monospace, monospace;',
        "  --radius-control: var(--ts-radius-control);", "  --radius-card: var(--ts-radius-card);",
        "  --radius-dialog: var(--ts-radius-dialog);", "  --radius-badge: var(--ts-radius-badge);",
        "  --shadow-card: var(--ts-elevation-card);", "  --shadow-popover: var(--ts-elevation-popover);", "  --shadow-dialog: var(--ts-elevation-dialog);",
        "  --container-content: var(--ts-size-content-max); --container-reading: var(--ts-size-reading-max);",
        "  --spacing-sidebar: var(--ts-size-sidebar); --spacing-topbar: var(--ts-size-topbar);",
        "  --ease-standard: var(--ts-motion-easing-standard);", "  --ease-enter: var(--ts-motion-easing-enter);", "  --ease-exit: var(--ts-motion-easing-exit);",
        "}", "",
        "@theme {",
        "  --spacing: 0.25rem; /* 4px base: p-1 = 4px, p-4 = 16px */",
        "  --breakpoint-sm: 40rem; --breakpoint-md: 48rem; --breakpoint-lg: 64rem; --breakpoint-xl: 80rem; --breakpoint-2xl: 96rem;",
        "  --text-xs: 0.75rem; --text-xs--line-height: 1rem;",
        "  --text-sm: 0.875rem; --text-sm--line-height: 1.25rem;",
        "  --text-base: 1rem; --text-base--line-height: 1.5rem;",
        "  --text-lg: 1.125rem; --text-lg--line-height: 1.75rem;",
        "  --text-xl: 1.25rem; --text-xl--line-height: 1.75rem;",
        "  --text-2xl: 1.5rem; --text-2xl--line-height: 2rem;",
        "  --text-3xl: 1.875rem; --text-3xl--line-height: 2.25rem;",
        "  --text-4xl: 2.25rem; --text-4xl--line-height: 2.75rem;",
        "}", "",
        '@custom-variant dark (&:where([data-theme="dark"], [data-theme="dark"] *));', "",
    ]
    files["tailwind.css"] = "\n".join(tw)

    # Figma Variables mapping
    def fig_name(path): return path.split(".", 1)[1].replace(".", "/")
    prim_vars, sem_vars = [], []
    for path, node, t in all_tokens:
        if path.startswith("primitive.color.") and "colorSpace" in node["$value"]:
            prim_vars.append({"name": fig_name(path), "type": "COLOR", "values": {"Value": node["$value"]["hex"] if "alpha" not in node["$value"] else css_value(node["$value"], "color")}})
        if path.startswith("semantic.color."):
            lv, dv = node["$value"], node["$extensions"]["org.truestead.modes"]["dark"]
            sem_vars.append({"name": fig_name(path).replace("color/", "", 1), "type": "COLOR",
                             "values": {"Light": {"alias": fig_name(lv.strip("{}"))}, "Dark": {"alias": fig_name(dv.strip("{}"))}},
                             "codeSyntax": {"WEB": f"var({css_name(path)})"}})
        if path.startswith(("semantic.space.", "semantic.radius.", "semantic.size.")):
            v = resolve(node["$value"])
            sem_vars.append({"name": fig_name(path), "type": "FLOAT", "values": {"Light": v["value"], "Dark": v["value"]},
                             "codeSyntax": {"WEB": f"var({css_name(path)})"}})
    figma = {"$description": "Mapping of Truestead tokens to Figma Variables: import with a DTCG-aware plugin or the Figma Variables REST API. Generated from tokens.json.",
             "collections": [{"name": "Truestead / Primitives", "modes": ["Value"], "variables": prim_vars},
                             {"name": "Truestead / Semantic", "modes": ["Light", "Dark"], "variables": sem_vars}]}
    files["figma-variables.json"] = json.dumps(figma, indent=2) + "\n"
    files["tokens.json"] = json.dumps(tokens, indent=2, ensure_ascii=False) + "\n"

    return files


def contrast(resolve):
    """Return (markdown table, failure count, pair count) for the recommended pairs."""
    # ---------------------------------------------------------------- contrast report
    def lum(h):
        h = h.lstrip("#"); r, g, b = (int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
        f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    def cr(a, b):
        la, lb = sorted([lum(a), lum(b)], reverse=True); return (la + 0.05) / (lb + 0.05)
    def hexof(p, mode):
        return resolve("{semantic.color." + p + "}", mode)["hex"]
    PAIRS = [
     ("text.primary", "bg.canvas", 4.5), ("text.primary", "bg.surface", 4.5), ("text.primary", "bg.surface-raised", 4.5),
     ("text.secondary", "bg.canvas", 4.5), ("text.secondary", "bg.surface", 4.5), ("text.secondary", "bg.surface-sunken", 4.5),
     ("text.muted", "bg.canvas", 4.5), ("text.muted", "bg.surface", 4.5),
     ("text.link", "bg.canvas", 4.5), ("text.link", "bg.surface", 4.5), ("text.link", "bg.selected", 4.5),
     ("text.accent", "bg.surface", 4.5),
     ("text.on-primary", "action.primary", 4.5), ("text.on-primary", "action.primary-hover", 4.5),
     ("text.primary", "action.secondary", 4.5), ("text.on-danger", "action.danger", 4.5),
     ("text.inverse", "bg.inverse", 4.5),
     ("money.inflow", "bg.surface", 4.5), ("money.outflow", "bg.surface", 4.5), ("money.unknown", "bg.surface", 4.5),
     *[(f"status.{s}.fg", f"status.{s}.bg", 4.5) for s in ("success", "warning", "danger", "info")],
     *[(f"fact.{s}.fg", f"fact.{s}.bg", 4.5) for s in ("verified", "derived", "inferred", "unknown")],
     ("border.input", "bg.surface", 3.0), ("border.input", "bg.canvas", 3.0),
     ("border.focus", "bg.surface", 3.0), ("border.focus", "bg.canvas", 3.0),
     *[(f"status.{s}.icon", "bg.surface", 3.0) for s in ("success", "warning", "danger", "info")],
     *[(f"data.series-{i}", "bg.surface", 3.0) for i in range(1, 6)],
     ("data.axis", "bg.surface", 4.5),
    ]
    rows, fails = [], 0
    for fg, bg, mn in PAIRS:
        cells = []
        for mode in ("light", "dark"):
            a, b = hexof(fg, mode), hexof(bg, mode); r = cr(a, b); ok = r >= mn; fails += not ok
            cells.append(f"{a} on {b} | **{r:.2f}** {'✅' if ok else '❌'}")
        rows.append(f"| `{fg}` on `{bg}` | {mn}:1 | " + " | ".join(cells) + " |")
    report = ("| Pair (semantic tokens) | Needs | Light colours | Light ratio | Dark colours | Dark ratio |\n|---|---|---|---|---|---|\n" + "\n".join(rows))



    return report, fails, len(PAIRS) * 2


def generate(repo=REPO):
    """Build everything; return (files by repo-relative path, errors, contrast failures)."""
    tokens = build_tokens()
    errors, all_tokens, resolve = analyse(tokens)
    if errors:
        return {}, errors, 0
    files = render(tokens, all_tokens, resolve)
    report, fails, _pairs = contrast(resolve)
    out = {os.path.join("design-system", "tokens", name): text for name, text in files.items()}
    out[os.path.join("docs", "brand", "contrast-table.md")] = report + "\n"
    return out, errors, fails


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if committed files differ")
    parser.add_argument("--repo", default=REPO)
    args = parser.parse_args(argv)
    files, errors, fails = generate(args.repo)
    for e in errors:
        print("ERR", e)
    if errors or fails:
        print(f"tokens invalid: {len(errors)} errors, {fails} contrast failures")
        return 1
    stale = []
    for rel, text in files.items():
        path = os.path.join(args.repo, rel)
        current = io.open(path, encoding="utf-8", newline="").read() if os.path.exists(path) else None
        if current != text:
            stale.append(rel)
            if not args.check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    if args.check and stale:
        print("generated files are out of date, run build_tokens.py: " + ", ".join(stale))
        return 1
    print("tokens ok" + (f", updated {len(stale)} file(s)" if stale else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
