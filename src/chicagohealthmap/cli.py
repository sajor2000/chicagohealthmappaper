import typer

from chicagohealthmap import __version__

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Run Chicago Health Map scientific pipelines."""


@app.command()
def version() -> None:
    typer.echo(f"chicagohealthmap {__version__}")
