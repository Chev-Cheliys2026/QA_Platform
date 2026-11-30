import os
from pathlib import Path

from playwright.sync_api import Page

AXE_SCRIPT = Path(
    os.getenv("AXE_SCRIPT", str(Path(__file__).parent / "node_modules/axe-core/axe.min.js"))
)


def assert_accessible(page: Page) -> None:
    page.add_script_tag(path=AXE_SCRIPT)
    checks = page.evaluate("""async () => {
        const {violations} = await axe.run({
            runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']}
        });
        return violations.map(({id, nodes}) => ({
            id, count: nodes.length
        }));
    }""")
    assert not checks, f"axe violations: {checks}"


def assert_expanded_copy_fits(page: Page) -> None:
    page.set_viewport_size({"width": 320, "height": 720})
    overflow = page.evaluate("""() => {
        const changes = [];
        for (const root of document.querySelectorAll('header, main')) {
            const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
            while (walker.nextNode()) {
                const node = walker.currentNode;
                const value = node.nodeValue.trim();
                if (!value || node.parentElement.closest('script,style,[aria-hidden=true]')) continue;
                changes.push([node, node.nodeValue]);
                const words = value.split(/\\s+/);
                const extra = words.slice(0, Math.ceil(words.length / 2)).join(' ');
                node.nodeValue = '⟦' + value + ' ' + extra + '⟧';
            }
        }
        try {
            return document.documentElement.scrollWidth > window.innerWidth;
        } finally {
            for (const [node, value] of changes) node.nodeValue = value;
        }
    }""")
    assert not overflow, "expanded copy overflows a 320px viewport"
