// Rejects hard-coded visual values in UI code (DESIGN_RULES.md section 1): colour literals, Tailwind
// palette classes, arbitrary pixel/colour values and inline style colours. Tokens only.

const PALETTE =
  "slate|gray|grey|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|white|black";
const PREFIX =
  "bg|text|border|ring|fill|stroke|from|to|via|divide|outline|shadow|accent|caret|decoration|placeholder";

// bg-teal-700, text-gray-500, border-white, hover:bg-red-50/50 ...
const PALETTE_CLASS = new RegExp(`(?:^|[\\s:!])(?:${PREFIX})-(?:${PALETTE})(?:-\\d{2,3})?(?![\\w-])`);
// p-[13px], text-[#333], bg-[rgb(1,2,3)], w-[calc(100%-12px)]: px values and colour functions
const ARBITRARY = /-\[[^\]]*(?:\d\s*px|#[0-9a-fA-F]{3,8}|rgba?\(|hsla?\(|oklch\()[^\]]*\]/;
// a string that is a colour on its own: "#12564F", "rgb(1 2 3)"
const COLOUR_LITERAL = /^\s*(?:#[0-9a-fA-F]{3,8}|(?:rgba?|hsla?|oklch)\([^)]*\))\s*$/;
const STYLE_COLOUR_KEY = /^(?:color|background|backgroundColor|borderColor|fill|stroke|outlineColor|boxShadow)$/;

export function classify(text) {
  if (COLOUR_LITERAL.test(text)) return "a raw colour value";
  if (PALETTE_CLASS.test(text)) return "a Tailwind palette class";
  if (ARBITRARY.test(text)) return "an arbitrary value";
  return null;
}

const rule = {
  meta: {
    type: "problem",
    schema: [],
    messages: {
      raw: "Raw design value ({{kind}}): use a token utility such as bg-action-primary or p-4 (DESIGN_RULES.md section 1).",
      style: "Inline style colours are banned: use a token class or var(--ts-...).",
    },
  },
  create(context) {
    function check(node, text) {
      const kind = classify(text);
      if (kind) context.report({ node, messageId: "raw", data: { kind } });
    }
    return {
      Literal(node) {
        if (typeof node.value === "string") check(node, node.value);
      },
      TemplateElement(node) {
        check(node, node.value.cooked ?? "");
      },
      JSXAttribute(node) {
        if (node.name.name !== "style" || node.value?.type !== "JSXExpressionContainer") return;
        const expr = node.value.expression;
        if (expr.type !== "ObjectExpression") return;
        for (const prop of expr.properties) {
          const key = prop.key?.name ?? prop.key?.value;
          const value = prop.value;
          if (
            prop.type === "Property" &&
            STYLE_COLOUR_KEY.test(String(key)) &&
            value.type === "Literal" &&
            typeof value.value === "string" &&
            !value.value.startsWith("var(")
          ) {
            context.report({ node: prop, messageId: "style" });
          }
        }
      },
    };
  },
};

const plugin = { rules: { "no-raw-design-values": rule } };
export default plugin;
