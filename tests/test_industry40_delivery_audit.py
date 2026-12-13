from industry40.delivery_audit import build_audit, render_html


def test_audit_all_pass():
    doc = build_audit()
    assert doc["schema"] == "plc-scara/delivery-audit/1.0"
    assert doc["status"] == "PASS"
    assert doc["passed"] == doc["total"] == 7


def test_pdf_page_account():
    rows = {x["file"]: x for x in build_audit()["page_rows"]}
    assert rows["docs/主线版.pdf"]["actual"] == 12
    assert rows["docs/换厂复算.pdf"]["actual"] == 2
    assert rows["docs/案例说明.pdf"]["actual"] == 54
    assert rows["docs/Executive-Brief-EN.pdf"]["actual"] == 6
    assert rows["docs/项目升级-v52-投递版.pdf"]["actual"] == 4
    assert rows["docs/工业交付升级-v55.pdf"]["actual"] == 9
    assert rows["docs/工业交付升级-v56.pdf"]["actual"] == 10


def test_no_broken_links():
    checks = {c["id"]: c for c in build_audit()["checks"]}
    assert checks["links"]["ok"] is True
    assert "全通" in checks["links"]["detail"]


def test_html_renders_status_and_rows():
    html = render_html(build_audit())
    assert "PASS · 7/7" in html
    assert html.count('class="s"') == 7
    assert "页数账" in html
