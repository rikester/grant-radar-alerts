from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config import NicheConfig, ScoredOpportunity, load_niches, load_settings
from .delivery import send_niche_brief_to_subscribers
from .outputs import write_niche_outputs
from .scorer import GeminiOpportunityScorer
from .site_builder import build_grant_radar_site
from .sources import collect_niche_opportunities
from .state import StateStore

console = Console()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grant-radar",
        description="Poll live federal grants/contracts, score Go/No-Go with Gemini, and generate email-ready briefs.",
    )
    parser.add_argument(
        "--niche",
        action="append",
        dest="niches",
        help="Run only the specified niche id(s) from niches.json (repeatable).",
    )
    parser.add_argument(
        "--max-score",
        type=int,
        default=None,
        help="Override max new opportunities to score per niche.",
    )
    parser.add_argument(
        "--include-seen",
        action="store_true",
        help="Include opportunities already recorded in work/state.json (useful for previewing).",
    )
    parser.add_argument(
        "--no-save-state",
        action="store_true",
        help="Do not update work/state.json after this run.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Force offline heuristic scorer without calling Gemini.",
    )
    parser.add_argument(
        "--date",
        dest="run_date",
        default=date.today().isoformat(),
        help="Date label for generated output files (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--niches-file",
        type=Path,
        default=None,
        help="Optional custom path to niches.json.",
    )
    parser.add_argument(
        "--send",
        action="store_true",
        help="Deliver generated HTML briefs to active subscribers in subscribers.json via SMTP.",
    )
    parser.add_argument(
        "--build-site-only",
        action="store_true",
        help="Regenerate site/index.html from existing output CSVs without scanning federal APIs.",
    )
    return parser


def _select_niches(all_niches: list[NicheConfig], requested: list[str] | None) -> list[NicheConfig]:
    if requested:
        req_set = {r.strip() for r in requested if r.strip()}
        selected = [n for n in all_niches if n.id in req_set]
        missing = req_set - {n.id for n in selected}
        if missing:
            console.print(f"[yellow]Warning: unknown niche id(s) ignored: {', '.join(sorted(missing))}[/yellow]")
        return selected
    return [n for n in all_niches if n.enabled]


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = load_settings()
    niches_path = args.niches_file or settings.niches_path
    all_niches = load_niches(niches_path)

    if args.build_site_only:
        site_path = build_grant_radar_site(settings, all_niches)
        console.print(f"[bold green]Generated Grant Radar storefront:[/bold green] {site_path}")
        return 0

    selected_niches = _select_niches(all_niches, args.niches)

    if not selected_niches:
        console.print("[red]No enabled niches matched. Check niches.json or --niche arguments.[/red]")
        return 1

    key_status = (
        f"configured ({settings.gemini_key_source})"
        if settings.gemini_api_key and not args.offline
        else ("offline mode (--offline)" if args.offline else "not set — using offline heuristic")
    )
    sam_status = "enabled" if settings.sam_api_key else "disabled (optional SAM_API_KEY not set)"

    console.print(
        Panel.fit(
            f"[bold cyan]Grant Radar Bot[/bold cyan]  |  Run Date: [bold]{args.run_date}[/bold]\n"
            f"Gemini Key: [green]{key_status}[/green]  |  Models: {', '.join(settings.gemini_models)}\n"
            f"Sources: Grants.gov Search2 (live) + SAM.gov ({sam_status})",
            border_style="cyan",
        )
    )

    state = StateStore(settings.state_path)
    scorer = GeminiOpportunityScorer(
        api_key=settings.gemini_api_key,
        models=settings.gemini_models,
        force_offline=args.offline,
    )

    total_new_scored = 0

    for niche in selected_niches:
        console.print(f"\n[bold]Scanning niche:[/bold] [cyan]{niche.name}[/cyan] (`{niche.id}`)")
        max_to_score = args.max_score if args.max_score is not None else niche.max_results_to_score

        raw_opps, fetch_warnings = collect_niche_opportunities(
            niche,
            sam_api_key=settings.sam_api_key,
            enrich_limit=max(max_to_score + 4, 10),
        )
        for warn in fetch_warnings:
            console.print(f"  [yellow]! {warn}[/yellow]")

        fresh_opps = [
            opp
            for opp in raw_opps
            if args.include_seen or not state.is_seen(opp.opportunity_id, niche.id)
        ]
        skipped_seen = len(raw_opps) - len(fresh_opps)

        console.print(
            f"  Fetched [bold]{len(raw_opps)}[/bold] opportunities "
            f"([dim]{skipped_seen} already alerted[/dim], [bold green]{len(fresh_opps)} new[/bold green])."
        )

        to_score = fresh_opps[:max_to_score]
        scored_items: list[ScoredOpportunity] = []
        for idx, opp in enumerate(to_score, start=1):
            console.print(f"  [{idx}/{len(to_score)}] Scoring: {opp.title[:82]}...")
            score = scorer.score(opp, niche)
            scored_items.append(ScoredOpportunity(opportunity=opp, score=score))

        # Sort highest fit score first
        scored_items.sort(key=lambda item: item.score.fit_score, reverse=True)
        total_new_scored += len(scored_items)

        bundle = write_niche_outputs(niche, scored_items, args.run_date, settings)

        if not args.no_save_state:
            for item in scored_items:
                state.mark_seen(
                    item.opportunity.opportunity_id,
                    niche.id,
                    title=item.opportunity.title,
                    source=item.opportunity.source,
                    fit_score=item.score.fit_score,
                )
            state.save()

        # Print Rich summary table for this niche
        table = Table(title=f"{niche.name} — Top Scored ({len(scored_items)})", show_lines=False)
        table.add_column("Score", justify="center", style="bold")
        table.add_column("Decision", justify="center")
        table.add_column("Title", max_width=46)
        table.add_column("Agency", max_width=24)
        table.add_column("Deadline", max_width=14)
        table.add_column("Engine", style="dim")

        for item in scored_items:
            dec = item.score.decision
            dec_style = "green" if dec == "GO" else ("yellow" if dec == "MAYBE" else "red")
            table.add_row(
                f"{item.score.fit_score}/10",
                f"[{dec_style}]{dec}[/{dec_style}]",
                item.opportunity.title[:46],
                item.opportunity.agency[:24],
                item.score.deadline[:14],
                item.score.scoring_engine,
            )

        if scored_items:
            console.print(table)
        console.print(f"  [green]Saved outputs ->[/green] {bundle.niche_dir}")
        console.print(f"    • Brief (MD):   {bundle.markdown_path.name}")
        console.print(f"    • Brief (HTML): {bundle.html_path.name}")
        console.print(f"    • Pitch Draft:  {bundle.pitch_eml_path.name}")
        console.print(f"    • Tracker CSV:  {bundle.csv_path.name}")

        if args.send:
            report = send_niche_brief_to_subscribers(
                niche_id=niche.id,
                niche_name=niche.name,
                run_date=args.run_date,
                html_path=bundle.html_path,
                markdown_path=bundle.markdown_path,
                settings=settings,
                dry_run=not settings.has_smtp,
            )
            if report.sent > 0:
                console.print(
                    f"    • [bold green]Delivered:[/bold green] {report.sent}/{report.attempted} active subscriber(s)"
                )
            else:
                console.print(
                    f"    • [yellow]Delivery skipped:[/yellow] {report.skipped_reason} (matched {report.attempted})"
                )

    site_path = build_grant_radar_site(settings, all_niches)

    for warn in scorer.warnings:
        console.print(f"[yellow]! {warn}[/yellow]")

    console.print(
        f"\n[bold green]Done.[/bold green] Scored {total_new_scored} opportunities across "
        f"{len(selected_niches)} niche(s). State tracks {state.total_tracked()} total opportunity IDs.\n"
        f"  Storefront HTML: {site_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
