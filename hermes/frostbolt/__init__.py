"""One opt-in local plugin. Heavy work is never started during import."""
def register(ctx):
    from .bridge import Bridge
    Bridge(ctx).install()
