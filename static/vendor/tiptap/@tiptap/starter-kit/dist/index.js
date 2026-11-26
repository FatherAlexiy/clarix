import { Extension } from "../../core/dist/index.js";
import { Blockquote } from "../../extension-blockquote/dist/index.js";
import { Bold } from "../../extension-bold/dist/index.js";
import { Code } from "../../extension-code/dist/index.js";
import { CodeBlock } from "../../extension-code-block/dist/index.js";
import { Document } from "../../extension-document/dist/index.js";
import { HardBreak } from "../../extension-hard-break/dist/index.js";
import { Heading } from "../../extension-heading/dist/index.js";
import { HorizontalRule } from "../../extension-horizontal-rule/dist/index.js";
import { Italic } from "../../extension-italic/dist/index.js";
import { Link } from "../../extension-link/dist/index.js";
import { BulletList, ListItem, ListKeymap, OrderedList } from "../../extension-list/dist/index.js";
import { Paragraph } from "../../extension-paragraph/dist/index.js";
import { Strike } from "../../extension-strike/dist/index.js";
import { Text } from "../../extension-text/dist/index.js";
import { Underline } from "../../extension-underline/dist/index.js";
import { Dropcursor, Gapcursor, TrailingNode, UndoRedo } from "../../extensions/dist/index.js";
//#region src/starter-kit.ts
/**
* The starter kit is a collection of essential editor extensions.
*
* It’s a good starting point for building your own editor.
*/
const StarterKit = Extension.create({
	name: "starterKit",
	addExtensions() {
		const extensions = [];
		if (this.options.bold !== false) extensions.push(Bold.configure(this.options.bold));
		if (this.options.blockquote !== false) extensions.push(Blockquote.configure(this.options.blockquote));
		if (this.options.bulletList !== false) extensions.push(BulletList.configure(this.options.bulletList));
		if (this.options.code !== false) extensions.push(Code.configure(this.options.code));
		if (this.options.codeBlock !== false) extensions.push(CodeBlock.configure(this.options.codeBlock));
		if (this.options.document !== false) extensions.push(Document.configure(this.options.document));
		if (this.options.dropcursor !== false) extensions.push(Dropcursor.configure(this.options.dropcursor));
		if (this.options.gapcursor !== false) extensions.push(Gapcursor.configure(this.options.gapcursor));
		if (this.options.hardBreak !== false) extensions.push(HardBreak.configure(this.options.hardBreak));
		if (this.options.heading !== false) extensions.push(Heading.configure(this.options.heading));
		if (this.options.undoRedo !== false) extensions.push(UndoRedo.configure(this.options.undoRedo));
		if (this.options.horizontalRule !== false) extensions.push(HorizontalRule.configure(this.options.horizontalRule));
		if (this.options.italic !== false) extensions.push(Italic.configure(this.options.italic));
		if (this.options.listItem !== false) extensions.push(ListItem.configure(this.options.listItem));
		if (this.options.listKeymap !== false) {
			var _this$options;
			extensions.push(ListKeymap.configure((_this$options = this.options) === null || _this$options === void 0 ? void 0 : _this$options.listKeymap));
		}
		if (this.options.link !== false) {
			var _this$options2;
			extensions.push(Link.configure((_this$options2 = this.options) === null || _this$options2 === void 0 ? void 0 : _this$options2.link));
		}
		if (this.options.orderedList !== false) extensions.push(OrderedList.configure(this.options.orderedList));
		if (this.options.paragraph !== false) extensions.push(Paragraph.configure(this.options.paragraph));
		if (this.options.strike !== false) extensions.push(Strike.configure(this.options.strike));
		if (this.options.text !== false) extensions.push(Text.configure(this.options.text));
		if (this.options.underline !== false) {
			var _this$options3;
			extensions.push(Underline.configure((_this$options3 = this.options) === null || _this$options3 === void 0 ? void 0 : _this$options3.underline));
		}
		if (this.options.trailingNode !== false) {
			var _this$options4;
			extensions.push(TrailingNode.configure((_this$options4 = this.options) === null || _this$options4 === void 0 ? void 0 : _this$options4.trailingNode));
		}
		return extensions;
	}
});
//#endregion
//#region src/index.ts
var src_default = StarterKit;
//#endregion
export { StarterKit, src_default as default };

//# sourceMappingURL=index.js.map