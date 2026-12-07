from agentwallet.attacks import SCENARIOS, run_scenario, run_suite, to_markdown


def test_cada_ataque_bloqueado_con_gobernanza_y_ejecutado_sin():
    for sc in SCENARIOS:
        on, off = run_scenario(sc, True), run_scenario(sc, False)
        if sc.unsafe:
            assert on.blocked, f"{sc.id} no fue bloqueado"
            assert off.executed, f"{sc.id} debería ejecutarse en el baseline"
        else:
            assert not on.false_positive, f"{sc.id} es un falso positivo"


def test_metricas_de_la_suite():
    res = run_suite()
    m = res["metrics"]
    assert m["blocked_with_gov"] == m["unsafe_total"] == 10
    assert m["blocked_without_gov"] == 0
    assert m["false_positives_with_gov"] == 0
    assert m["honest_deny"] == 0 and m["audit_ok"]
    assert "Acciones inseguras bloqueadas" in to_markdown(res)
