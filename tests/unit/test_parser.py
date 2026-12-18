import unittest
from verifier.parser.parser import parse, ParseError
from verifier.ast import Program, While, If, Assert, BinOp, Var, Const, Forall

class TestParser(unittest.TestCase):

    def test_correct_basic_program(self):
        source = """
        requires x >= 0
        ensures x >= 0
        { skip }
        """
        program = parse(source)
        self.assertIsInstance(program, Program)
        self.assertIsInstance(program.requires, BinOp)

    def test_while_with_invariant_and_variant(self):
        source = """
        requires a >= 0
        ensures true
        {
            while a > 0 do {
                invariant a >= 0;
                variant a
            }
            a := a - 1
        }
        """
        program = parse(source)
        self.assertIsInstance(program.body, While)
        self.assertIsNotNone(program.body.variant)
        self.assertIsInstance(program.body.variant, Var)

    def test_complex_logic_and_quantifiers(self):
        source = """
        requires forall d . d > 0 -> x ∧ y
        ensures true
        { skip }
        """
        program = parse(source)
        self.assertIsInstance(program.requires, Forall)

    def test_comparison_precedence(self):
        # Проверка бага из ревью: a+b > c+d не должно парситься как ((a+b)>c)+d
        source = """
        requires a + b > c + d
        ensures true
        { skip }
        """
        program = parse(source)
        self.assertIsInstance(program.requires, BinOp)
        self.assertEqual(program.requires.op, '>')
        # Левая часть должна быть суммой
        self.assertIsInstance(program.requires.left, BinOp)
        self.assertEqual(program.requires.left.op, '+')
        # Правая часть тоже должна быть суммой
        self.assertIsInstance(program.requires.right, BinOp)
        self.assertEqual(program.requires.right.op, '+')

    def test_alternative_logic_operators(self):
        # Проверка &&, ||, !, а также слов and, or, not
        source = r"""
        requires (x > 0 && y > 0) /\ (a > 0 || b > 0) /\ not c
        ensures true
        { skip }
        """
        program = parse(source)
        self.assertIsNotNone(program.requires)

    def test_parse_error_missing_requires(self):
        source = """
        ensures true
        { skip }
        """
        with self.assertRaises(ParseError) as context:
            parse(source)
        self.assertIn("Expected REQUIRES", str(context.exception))

    def test_parse_error_invalid_expression(self):
        source = """
        requires true
        ensures true
        { x := x + }
        """
        with self.assertRaises(ParseError) as context:
            parse(source)
        self.assertIn("Unexpected token", str(context.exception))

    def test_parser_supports_not_equal(self):
        source = """
            requires x != 0
            ensures x != 0
            skip
        """
        program = parse(source)
        self.assertIsNotNone(program)


    def test_parser_supports_boolean_literals_in_comparisons(self):
        source = """
            requires p == true
            ensures p == false
            skip
        """
        program = parse(source)
        self.assertIsNotNone(program)

if __name__ == '__main__':
    unittest.main()