"""Blockchain networks the wallet accepts for USDT, and their address rules."""

import base64
import binascii
import re
from dataclasses import dataclass


FEE_ESTIMATES_CHECKED = "October 2026"

TON_FRIENDLY_ADDRESS = re.compile(r"^[A-Za-z0-9_/+-]{48}$")
TON_RAW_ADDRESS = re.compile(r"^(?:-1|0):[0-9A-Fa-f]{64}$")
POLYGON_ADDRESS = re.compile(r"^0x[0-9A-Fa-f]{40}$")


@dataclass(frozen=True)
class WalletNetwork:
    code: str
    name: str
    token_standard: str
    address_format: str
    fee_estimate: str
    token_contract: str
    wrong_network_warning: str


WALLET_NETWORKS = {
    "TON": WalletNetwork(
        code="TON",
        name="TON",
        token_standard="USDT Jetton",
        address_format="48 characters, usually starting with EQ or UQ",
        fee_estimate="About $0.002 to $0.02",
        token_contract="EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs",
        wrong_network_warning=(
            "Use only USDT on TON. Funds sent on another network, or a different token "
            "named USDT, can be lost. Addresses that require a memo are not supported."
        ),
    ),
    "POLYGON": WalletNetwork(
        code="POLYGON",
        name="Polygon",
        token_standard="USDT (USDT0) ERC-20",
        address_format="0x followed by 40 letters and numbers",
        fee_estimate="About $0.001 to $0.003",
        token_contract="0xc2132D05D31c914a87C6611C10748AEb04B58e8F",
        wrong_network_warning=(
            "Polygon addresses look the same as Ethereum and BNB Chain addresses. "
            "Confirm the other side uses USDT on Polygon, because funds sent on the "
            "wrong network can be lost."
        ),
    ),
}


_KECCAK_ROUND_CONSTANTS = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)
_KECCAK_ROTATIONS = (
    1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44,
)
_KECCAK_PERMUTATION = (
    10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1,
)
_LANE_MASK = (1 << 64) - 1


def _rotate_left(value, shift):
    return ((value << shift) | (value >> (64 - shift))) & _LANE_MASK


def _keccak_permute(state):
    for round_constant in _KECCAK_ROUND_CONSTANTS:
        columns = [
            state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20]
            for x in range(5)
        ]
        for x in range(5):
            mixed = columns[(x + 4) % 5] ^ _rotate_left(columns[(x + 1) % 5], 1)
            for y in range(0, 25, 5):
                state[x + y] ^= mixed
        moving = state[1]
        for rotation, target in zip(_KECCAK_ROTATIONS, _KECCAK_PERMUTATION):
            moving, state[target] = state[target], _rotate_left(moving, rotation)
        for y in range(0, 25, 5):
            row = state[y:y + 5]
            for x in range(5):
                state[y + x] = row[x] ^ (~row[(x + 1) % 5] & _LANE_MASK & row[(x + 2) % 5])
        state[0] ^= round_constant


def keccak256(data):
    """Original Keccak-256, which differs from hashlib's standardized SHA3-256 padding."""
    rate = 136
    padding = rate - len(data) % rate
    message = bytearray(data) + b"\x01" + bytes(padding - 1)
    message[-1] |= 0x80
    state = [0] * 25
    for offset in range(0, len(message), rate):
        for lane in range(rate // 8):
            start = offset + lane * 8
            state[lane] ^= int.from_bytes(message[start:start + 8], "little")
        _keccak_permute(state)
    return b"".join(lane.to_bytes(8, "little") for lane in state[:4])


def eip55_checksum(address):
    """Return a 0x address with the EIP-55 mixed-case checksum applied."""
    body = address[2:].lower()
    digest = keccak256(body.encode()).hex()
    return "0x" + "".join(
        char.upper() if int(digest[index], 16) >= 8 else char
        for index, char in enumerate(body)
    )


def ton_payload(address):
    """Return workchain plus account bytes for a valid TON address."""
    if TON_RAW_ADDRESS.fullmatch(address):
        workchain, account_id = address.split(":")
        return bytes([int(workchain) & 255]) + bytes.fromhex(account_id)
    return base64.b64decode(address.replace("+", "-").replace("/", "_"), altchars=b"-_")[1:34]


def _is_valid_ton_address(address):
    if TON_RAW_ADDRESS.fullmatch(address):
        return True
    if not TON_FRIENDLY_ADDRESS.fullmatch(address):
        return False
    try:
        decoded = base64.b64decode(address.replace("+", "-").replace("/", "_"), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error):
        return False
    return (
        len(decoded) == 36
        and decoded[0] in (0x11, 0x51)  # Mainnet bounceable and non-bounceable flags only.
        and decoded[1] in (0, 255)
        and binascii.crc_hqx(decoded[:34], 0).to_bytes(2, "big") == decoded[34:]
    )


def _polygon_has_checksum(address):
    body = address[2:]
    return not (body == body.lower() or body == body.upper())


def _is_valid_polygon_address(address):
    if not POLYGON_ADDRESS.fullmatch(address) or int(address[2:], 16) == 0:
        return False
    return not _polygon_has_checksum(address) or eip55_checksum(address) == address


def is_valid_address(network, address):
    if network == "TON":
        return _is_valid_ton_address(address)
    if network == "POLYGON":
        return _is_valid_polygon_address(address)
    return False


def address_has_checksum(network, address):
    if network == "TON":
        return not TON_RAW_ADDRESS.fullmatch(address)
    return _polygon_has_checksum(address)


def matching_network(address):
    """Return the supported network whose address rules accept this address."""
    return next((code for code in WALLET_NETWORKS if is_valid_address(code, address)), None)


def is_token_contract(network, address):
    """USDT sent to its own token contract cannot be recovered by the recipient."""
    contract = WALLET_NETWORKS[network].token_contract
    if network == "TON":
        return ton_payload(address) == ton_payload(contract)
    return address.lower() == contract.lower()
