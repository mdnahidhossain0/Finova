from django.conf import settings


def web3(request):
    return {"web3_wallet_enabled": settings.WEB3_WALLET_ENABLED}
