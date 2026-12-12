import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Kosply: fresher job-hunting agent for Bengaluru."""
