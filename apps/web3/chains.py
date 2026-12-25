"""Supported EVM networks. The browser receives this registry as page configuration."""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class Chain:
    chain_id: int
    name: str
    short_name: str
    alchemy_host: str
    native_symbol: str
    native_name: str
    explorer_url: str
    fee_model: str = "eip1559"  # "eip1559" or "legacy"
    op_stack: bool = False
    testnet: bool = False

    def public_config(self):
        return {
            "id": self.chain_id,
            "name": self.name,
            "shortName": self.short_name,
            "nativeSymbol": self.native_symbol,
            "nativeName": self.native_name,
            "explorerUrl": self.explorer_url,
            "feeModel": self.fee_model,
            "opStack": self.op_stack,
            "testnet": self.testnet,
        }


_CHAINS = (
    Chain(1, "Ethereum", "ETH", "eth-mainnet.g.alchemy.com", "ETH", "Ether", "https://etherscan.io"),
    Chain(10, "OP Mainnet", "OP", "opt-mainnet.g.alchemy.com", "ETH", "Ether", "https://optimistic.etherscan.io", op_stack=True),
    Chain(56, "BNB Smart Chain", "BNB", "bnb-mainnet.g.alchemy.com", "BNB", "BNB", "https://bscscan.com", fee_model="legacy"),
    Chain(137, "Polygon", "POL", "polygon-mainnet.g.alchemy.com", "POL", "POL", "https://polygonscan.com"),
    Chain(8453, "Base", "BASE", "base-mainnet.g.alchemy.com", "ETH", "Ether", "https://basescan.org", op_stack=True),
    Chain(42161, "Arbitrum One", "ARB", "arb-mainnet.g.alchemy.com", "ETH", "Ether", "https://arbiscan.io"),
    Chain(11155111, "Sepolia", "SEP", "eth-sepolia.g.alchemy.com", "ETH", "Sepolia Ether", "https://sepolia.etherscan.io", testnet=True),
)
_BY_ID = {chain.chain_id: chain for chain in _CHAINS}


def enabled_chains():
    return [chain for chain in _CHAINS if settings.WEB3_TESTNETS_ENABLED or not chain.testnet]


def get_chain(chain_id):
    chain = _BY_ID.get(chain_id)
    if chain is None or (chain.testnet and not settings.WEB3_TESTNETS_ENABLED):
        return None
    return chain
