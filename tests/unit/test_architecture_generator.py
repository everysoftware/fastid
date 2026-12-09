from scripts.generate_architecture_docs import check_srp, render_markdown, scan_domains


def test_scan_domains_discovers_core_modules() -> None:
    domains = scan_domains()
    names = {domain.name for domain in domains}
    assert {"auth", "database", "oauth", "security", "settings", "webhooks"} <= names


def test_render_markdown_contains_mermaid_and_table() -> None:
    md = render_markdown(scan_domains())
    assert "```mermaid" in md
    assert "flowchart LR" in md
    assert "| `auth` |" in md
    assert "| `settings` |" in md


def test_srp_check_passes() -> None:
    assert check_srp() == []
