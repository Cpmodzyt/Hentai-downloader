"""Multi-site anime scraper CLI."""

import json

from sites import SITES, AnimeResult, SiteUnavailable, get_site

# ── CLI ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import typer
    from rich.console import Console
    from rich.table import Table

    app = typer.Typer(
        help="Multi-site Hentai Anime Scraper - Search, Browse, Stream/Download"
    )
    console = Console()

    def print_results(
        results: list[AnimeResult], title: str, as_json: bool = False
    ) -> None:
        if as_json:
            console.print_json(
                json.dumps([r.as_dict() for r in results], default=str)
            )
            return
        if not results:
            console.print("[red]No results found.[/]")
            return
        table = Table(title=title)
        table.add_column("#", style="dim")
        table.add_column("Title", style="cyan")
        table.add_column("Site", style="magenta")
        table.add_column("Links", style="green")
        for i, r in enumerate(results, 1):
            link_summary = (
                "\n".join(f"[{sl.quality}] {sl.type}" for sl in r.links)
                or "[dim]-[/]"
            )
            table.add_row(str(i), r.title, r.site, link_summary)
        console.print(table)

    @app.command()
    def sites():
        """List all supported sites."""
        table = Table(title="Supported Sites")
        table.add_column("Name", style="cyan")
        table.add_column("URL", style="green")
        table.add_column("Status", style="yellow")
        for name, cls in SITES.items():
            status = "ok" if cls.available else "unavailable"
            table.add_row(name, cls.base_url, status)
        console.print(table)

    @app.command()
    def search(
        site: str = typer.Argument(..., help="Site name (use 'sites' command)"),
        query: str = typer.Argument(..., help="Search query"),
        no_links: bool = typer.Option(False, "--no-links", "-n"),
        limit: int = typer.Option(20, min=1, max=100),
        as_json: bool = typer.Option(False, "--json"),
    ):
        """Search anime on a site."""
        try:
            api = get_site(site)
            console.print(f"\n[bold cyan]Searching {api.name}: {query}[/]")
            results = (
                api.search_with_links(query)[:limit]
                if not no_links
                else api.search(query)[:limit]
            )
            print_results(results, f"{api.name} Search: {query}", as_json)
        except (ValueError, SiteUnavailable) as exc:
            console.print(f"[red]{exc}[/]")

    @app.command()
    def recent(
        site: str = typer.Argument(..., help="Site name"),
        page: int = typer.Option(1, help="Page number"),
        no_links: bool = typer.Option(False, "--no-links", "-n"),
        limit: int = typer.Option(20, min=1, max=100),
        as_json: bool = typer.Option(False, "--json"),
    ):
        """Browse recent uploads from a site."""
        try:
            api = get_site(site)
            console.print(f"\n[bold cyan]{api.name} Recent (page {page})[/]")
            results = api.browse_recent(page)[:limit]
            if not no_links:
                for result in results:
                    try:
                        result.links = api.get_links(result.url)
                    except Exception:  # noqa: BLE001 - keep listing usable
                        pass
            print_results(results, f"{api.name} Recent", as_json)
        except (ValueError, SiteUnavailable) as exc:
            console.print(f"[red]{exc}[/]")

    @app.command()
    def all_search(
        query: str = typer.Argument(..., help="Search query"),
        no_links: bool = typer.Option(False, "--no-links", "-n"),
        limit: int = typer.Option(20, min=1, max=100),
        as_json: bool = typer.Option(False, "--json"),
    ):
        """Search across ALL sites."""
        for name, cls in SITES.items():
            if not cls.available:
                console.print(f"[yellow]{name}: unavailable[/]")
                continue
            try:
                api = cls()
                console.print(f"\n[bold cyan]Searching {api.name}: {query}[/]")
                results = api.search(query)[:limit]
                if not no_links:
                    for result in results[:5]:
                        try:
                            result.links = api.get_links(result.url)
                        except Exception:  # noqa: BLE001
                            pass
                print_results(results, api.name, as_json)
            except Exception as exc:  # noqa: BLE001 - one site must not abort
                console.print(f"[red]{name}: {exc}[/]")

    @app.command()
    def all_recent(
        no_links: bool = typer.Option(False, "--no-links", "-n"),
        limit: int = typer.Option(10, min=1, max=100),
        as_json: bool = typer.Option(False, "--json"),
    ):
        """Browse recent uploads from ALL sites."""
        for name, cls in SITES.items():
            if not cls.available:
                console.print(f"[yellow]{name}: unavailable[/]")
                continue
            try:
                api = cls()
                console.print(f"\n[bold cyan]{api.name} Recent[/]")
                results = api.browse_recent()[:limit]
                if not no_links:
                    for result in results[:5]:
                        try:
                            result.links = api.get_links(result.url)
                        except Exception:  # noqa: BLE001
                            pass
                print_results(results, f"{api.name} Recent", as_json)
            except Exception as exc:  # noqa: BLE001 - one site must not abort
                console.print(f"[red]{name}: {exc}[/]")

    @app.command()
    def links(
        site: str = typer.Argument(..., help="Site name"),
        url: str = typer.Argument(..., help="Video URL"),
        as_json: bool = typer.Option(False, "--json"),
    ):
        """Get stream/download links for a video URL."""
        try:
            api = get_site(site)
            stream_links = api.get_links(url)
        except (ValueError, SiteUnavailable) as exc:
            console.print(f"[red]{exc}[/]")
            return
        if as_json:
            console.print_json(
                json.dumps([link.as_dict() for link in stream_links])
            )
            return
        if not stream_links:
            console.print("[red]No links found.[/]")
            return
        table = Table(title=f"Stream/Download Links ({api.name})")
        table.add_column("Quality", style="cyan")
        table.add_column("Type", style="green")
        table.add_column("URL", style="yellow")
        for link in stream_links:
            table.add_row(link.quality, link.type, link.url)
        console.print(table)

    app()
