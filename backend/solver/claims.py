"""Compiled logical claims for truth-and-lie constraints.

Claims use three-valued (Kleene) logic over partial domains: True, False, or
None (undecided). ``enforce(node, want)`` makes a claim take the truth value
``want`` by enforcing what that requires on its parts, but only when the
requirement is certain (e.g. an OR with one undecided part left).
"""

from __future__ import annotations

from dataclasses import dataclass

from solver.atoms import DifferentAtom, OrderAtom, SameAtom, Truth
from solver.compiled import CompiledPuzzle
from solver.context import Context
from solver.model import (
    AndClaim,
    Claim,
    DifferentClaim,
    IffClaim,
    NotClaim,
    OffsetClaim,
    OrClaim,
    SameClaim,
)

Atom = SameAtom | DifferentAtom | OrderAtom


@dataclass(frozen=True)
class AtomNode:
    atom: Atom


@dataclass(frozen=True)
class NotNode:
    child: Node


@dataclass(frozen=True)
class AndNode:
    children: tuple[Node, ...]


@dataclass(frozen=True)
class OrNode:
    children: tuple[Node, ...]


@dataclass(frozen=True)
class IffNode:
    left: Node
    right: Node


Node = AtomNode | NotNode | AndNode | OrNode | IffNode


def compile_claim(claim: Claim, c: CompiledPuzzle) -> Node:
    if isinstance(claim, SameClaim):
        return AtomNode(SameAtom(c.index[claim.a], c.index[claim.b]))
    if isinstance(claim, DifferentClaim):
        return AtomNode(DifferentAtom(c.index[claim.a], c.index[claim.b]))
    if claim.type in ("before", "after", "adjacent", "offset"):
        offset = claim.offset if isinstance(claim, OffsetClaim) else 0
        return AtomNode(OrderAtom(claim.type, c.index[claim.a], c.index[claim.b], c.category_index[claim.by], offset))
    if isinstance(claim, NotClaim):
        return NotNode(compile_claim(claim.claim, c))
    if isinstance(claim, AndClaim):
        return AndNode(tuple(compile_claim(x, c) for x in claim.claims))
    if isinstance(claim, OrClaim):
        return OrNode(tuple(compile_claim(x, c) for x in claim.claims))
    if isinstance(claim, IffClaim):
        return IffNode(compile_claim(claim.left, c), compile_claim(claim.right, c))
    # Validation rejects anything else; refuse rather than guess.
    raise TypeError(f"unsupported claim type {getattr(claim, 'type', type(claim).__name__)!r}")


def scope(node: Node, c: CompiledPuzzle) -> set[int]:
    if isinstance(node, AtomNode):
        return set(node.atom.scope(c))
    if isinstance(node, NotNode):
        return scope(node.child, c)
    if isinstance(node, (AndNode, OrNode)):
        return set().union(*(scope(x, c) for x in node.children))
    return scope(node.left, c) | scope(node.right, c)


def evaluate(node: Node, ctx: Context) -> Truth:
    if isinstance(node, AtomNode):
        return node.atom.evaluate(ctx)
    if isinstance(node, NotNode):
        value = evaluate(node.child, ctx)
        return None if value is None else not value
    if isinstance(node, AndNode):
        values = [evaluate(x, ctx) for x in node.children]
        if False in values:
            return False
        return True if all(v is True for v in values) else None
    if isinstance(node, OrNode):
        values = [evaluate(x, ctx) for x in node.children]
        if True in values:
            return True
        return False if all(v is False for v in values) else None
    left, right = evaluate(node.left, ctx), evaluate(node.right, ctx)
    if left is None or right is None:
        return None
    return left == right


def enforce(node: Node, want: bool, ctx: Context, cid: str, because: str) -> None:
    """Prune domains so that ``node`` can still evaluate to ``want``."""
    current = evaluate(node, ctx)
    if current is not None:
        if current != want:
            ctx.fail(cid, f"{because}, but it is already {'true' if current else 'false'}.")
        return
    if isinstance(node, AtomNode):
        if want:
            node.atom.enforce(ctx, cid, because)
        else:
            node.atom.enforce_negation(ctx, cid, because)
    elif isinstance(node, NotNode):
        enforce(node.child, not want, ctx, cid, because)
    elif isinstance(node, (AndNode, OrNode)):
        # AND must be true / OR must be false: every part is forced.
        forces_all = isinstance(node, AndNode) == want
        if forces_all:
            for child in node.children:
                enforce(child, want, ctx, cid, because)
        else:
            # AND must be false / OR must be true: forced only when a single
            # undecided part remains and the decided ones do not already help.
            undecided = [x for x in node.children if evaluate(x, ctx) is None]
            if len(undecided) == 1:
                enforce(undecided[0], want, ctx, cid, because)
    elif isinstance(node, IffNode):
        left, right = evaluate(node.left, ctx), evaluate(node.right, ctx)
        if left is not None:
            enforce(node.right, left == want, ctx, cid, because)
        elif right is not None:
            enforce(node.left, right == want, ctx, cid, because)
