"""Reproducer: mixed integer/float expression operands fail standard typing today."""

from dryv.author import dryv

values = dryv.Group("mixed_expression")
integer = dryv.expression.value(1)
decimal = dryv.expression.value(2.5)
Mixed = values.computation("Mixed", dryv.expression.add(integer, decimal))
app = dryv.App("mixed_expression").groups(values)
