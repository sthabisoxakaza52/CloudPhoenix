import click
import json
import os
import time
from .engine import load_config, check_and_remediate_all

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 
    'config', 
    'monitor-config.yaml'
)

@click.group()
@click.option('--config', default=DEFAULT_CONFIG_PATH, help='Path to monitor config file.')
@click.pass_context
def main(ctx, config):
    """CloudPhoenix infrastructure monitoring CLI."""
    ctx.ensure_object(dict)
    ctx.obj['CONFIG_PATH'] = config
    
    # Load configuration
    if not os.path.exists(config):
        click.echo(f"Error: Config file not found at {config}", err=True)
        ctx.exit(1)
        
    cfg = load_config(config)
    ctx.obj['CONFIG'] = cfg

@main.command()
@click.pass_context
def check(ctx):
    """Perform a one-off health check and remediation run."""
    config = ctx.obj['CONFIG']
    click.echo("Running single check & remediation cycle...")
    check_and_remediate_all(config)
    click.echo("Check completed.")

@main.command()
@click.pass_context
def status(ctx):
    """Print the current health summary for all configured resources."""
    from .engine import summarize_resource_health

    config = ctx.obj['CONFIG']
    summary = summarize_resource_health(config)
    click.echo(json.dumps(summary, indent=2))

@main.command()
@click.pass_context
def validate(ctx):
    """Check that the monitor configuration has the required fields."""
    from .engine import smoke_check

    config = ctx.obj['CONFIG']
    smoke_check(config)
    click.echo("Configuration is valid.")

@main.command()
@click.option('--interval', default=60, help='Polling interval in seconds.')
@click.pass_context
def run(ctx, interval):
    """Run monitor in a continuous polling loop."""
    config = ctx.obj['CONFIG']
    # Default to config value if exists, or use command option
    poll_interval = config.get("polling_interval", interval)
    
    click.echo(f"Starting CloudPhoenix polling loop. Interval: {poll_interval}s")
    click.echo("Press Ctrl+C to stop.")
    
    try:
        while True:
            click.echo(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] Running health checks...")
            check_and_remediate_all(config)
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        click.echo("\nMonitoring stopped by user.")

if __name__ == '__main__':
    main()
