from lxml import html

from kba.parse.html_text import render


def nodes(fragment):
    return list(html.fromstring(f"<div>{fragment}</div>"))


def test_paragraphs_inline_code_and_skipped_notes():
    text, code = render(
        nodes(
            '<p>Run <code>exampletool  --fix</code> on the <a href="x">'
            '<span class="mimir-link-warn-msg">This content is not included.</span>host</a>.</p>'
            "<p>Second\n  line</p><button>Copy code</button>"
        )
    )
    assert text == "Run `exampletool  --fix` on the host.\n\nSecond line"
    assert code == []


def test_nested_lists_keep_numbers_and_code_stays_verbatim():
    text, code = render(
        nodes(
            '<ol start="2"><li><p>Edit the file:</p><pre>key: value\n  nested: true</pre></li>'
            "<li>Restart<ul><li>ExampleApp 4</li><li>ExampleApp 5</li></ul></li></ol>"
        )
    )
    assert text == (
        "2. Edit the file:\n\n   ```\n   key: value\n     nested: true\n   ```\n\n"
        "3. Restart\n\n   - ExampleApp 4\n\n   - ExampleApp 5"
    )
    assert code == ["key: value\n  nested: true"]


def test_headings_and_tables():
    text, _ = render(
        nodes("<h3>Option A</h3><table><tr><th>Name</th><th>Value</th></tr><tr><td>a</td><td>1</td></tr></table>")
    )
    assert text == "### Option A\n\n| Name | Value |\n\n| a | 1 |"
