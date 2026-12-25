from django.utils.functional import SimpleLazyObject


def fx(request):
    """`fx_local`: the signed-in user's local-currency estimate context, loaded only if a page uses it."""

    def load():
        from .services import local_context

        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return {}
        return local_context(user) or {}

    return {"fx_local": SimpleLazyObject(load)}
