        cex: Dict[str, Value] = {}
        for name in sorted(target_names):
            if name in free_vars:
                val = model.eval(free_vars[name], model_completion=True)
                cex[name] = self._z3_val_to_python(val)
        return cex

    @staticmethod
    def _z3_val_to_python(val: z3.ExprRef) -> Value:
        if z3.is_int_value(val):
            return val.as_long()
        if z3.is_rational_value(val):
            return Fraction(val.numerator_as_long(), val.denominator_as_long())
        if z3.is_true(val):
            return True
        if z3.is_false(val):
            return False
        return str(val)

    @staticmethod
    def _format_unknown_reason(raw_reason: str) -> str:
        if raw_reason == "timeout":
            return "превышено время ожидания решателя (таймаут)"
        if "incomplete" in raw_reason:
            return f"неполная теория решателя ({raw_reason})"
        return raw_reason

    @staticmethod
    def _build_proved_verdict() -> Verdict:
        return Verdict(status="proved")

    @staticmethod
    def _build_failed_verdict(vc: VC, counterexample: Dict[str, Value]) -> Verdict:
        return Verdict(
            status="failed",
            model=counterexample,
            failed_vcs=[vc],
        )

    @staticmethod
    def _build_unknown_verdict(reason: str, unknown_vcs: List[VC]) -> Verdict:
        return Verdict(
            status="unknown",
            reason=reason,
            failed_vcs=None,
        )
