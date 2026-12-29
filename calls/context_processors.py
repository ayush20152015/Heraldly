from .providers import get_provider


def calling_mode(request):
    return {"simulated_mode": get_provider().simulated}
