"""Reparo de oração do VALOR das triplas extraídas (write-side, pós-extração).

O extrator guarda o NÚCLEO do complemento (a data, o preço, o nome do serviço) e
descarta os modificadores que estavam na MESMA oração. O reparo devolve ao valor
(1) a oração de origem do objeto mais a oração imediatamente anterior — a que
introduz o referente que a seguinte modifica — e (2) o complemento preposicional
que a extração deixou no RÓTULO quando inverteu os papéis.

Anexa só quando o trecho traz radical de conteúdo NOVO, com o separador '; ' das
coalescências aceitas. Sujeito e relação passam intactos: os slot_keys (e com
eles o menu e o prompt do seletor) ficam byte-idênticos.
"""
from scene_memory.scene.scene import Scene
from scene_memory.scene.value_repair import repair_triples, repair_value
from scene_memory.types import MemoryUnit


def test_value_recovers_the_modifiers_of_its_own_clause():
    # a extração emitiu só o núcleo ("the 12th of june") e descartou o referente
    # que a mesma oração carrega ("the reception is booked for …")
    text = ("We toured three venues last weekend. "
            "The reception is booked for the 12th of June, "
            "right after the ceremony at the old chapel.")
    assert repair_value("reception date", "the 12th of june", text) == (
        "the 12th of june; the reception is booked for the 12th of june")


def test_window_includes_the_clause_that_introduces_the_referent():
    # a oração do objeto não nomeia o referente; a anterior nomeia
    text = "I signed the lease, and the move-in date is the 3rd of March."
    assert repair_value("move in date", "the 3rd of march", text) == (
        "the 3rd of march; i signed the lease "
        "the move-in date is the 3rd of march.")


def test_window_stops_at_the_clause_boundary_not_at_the_sentence_end():
    # a fronteira é a do FATO ASSERIDO: o que vem depois da conjunção é outro
    # fato e fica fora do valor
    text = ("The deposit was two hundred euros, "
            "although the caterer later asked for more.")
    repaired = repair_value("deposit paid", "two hundred euros", text)
    assert repaired == "two hundred euros; the deposit was two hundred euros"
    assert "caterer" not in repaired


def test_no_append_when_the_window_adds_no_new_content_stem():
    # a oração de origem já está inteira no valor (o extrator copiou o span):
    # anexá-la só duplicaria — o guard de radical novo barra
    assert repair_value("bikes owned", "i have four bikes",
                        "I have four bikes.") == "i have four bikes"


def test_label_prepositional_complement_is_echoed_into_the_value():
    # papéis invertidos: a proposição ficou no rótulo e o valor virou comentário
    assert repair_value("meeting at the riverside cafe", "3pm", "") == (
        "3pm; the riverside cafe")


def test_label_echo_skipped_when_the_complement_is_already_in_the_value():
    assert repair_value("conference in berlin", "berlin marathon weekend", "") == (
        "berlin marathon weekend")


def test_clause_window_and_label_echo_compose_in_one_pass():
    text = "Dinner is set for the 9th of May at the harbour bistro."
    assert repair_value("dinner at the harbour bistro", "the 9th of may", text) == (
        "the 9th of may; dinner is set for the 9th of may at the harbour bistro.")


def test_value_absent_from_the_unit_text_is_left_untouched():
    # cobertura abaixo de 50% dos tokens do objeto: sem frase de origem
    assert repair_value("bikes owned", "seventeen tandem bicycles",
                        "We talked about the weather all evening.") == (
        "seventeen tandem bicycles")


def test_empty_object_passes_through():
    assert repair_value("bikes owned", "", "I have four bikes.") == ""


def test_enumeration_item_value_recovers_the_body_of_its_item():
    # o extrator emitiu uma tripla por item e guardou o TÍTULO do item; o corpo,
    # que é o que o item asserta, ficou no texto
    text = ("Here are the two routes we compared:\n"
            "- Iron Hill Trail: eleven kilometers with a steep final climb\n"
            "- Cedar Loop: a flat five kilometer walk by the river")
    assert repair_value("recommended hike", "iron hill trail", text) == (
        "iron hill trail; "
        "iron hill trail: eleven kilometers with a steep final climb")


def test_numbered_item_marker_is_recognized_as_an_item():
    # "N." e "N)" abrem item tanto quanto o bullet; o corpo recuperado é o do
    # item DE ONDE o valor veio, nunca o do item vizinho
    text = ("Weekend plan:\n"
            "1. Sourdough starter: feed it twice a day for a week\n"
            "2) Bike service: new brake pads before the coastal ride")
    repaired = repair_value("weekend task", "bike service", text)
    assert repaired == ("bike service; 2) bike service; "
                        "bike service: new brake pads before the coastal ride")
    assert "sourdough" not in repaired


def test_plain_prose_line_is_not_recovered_as_an_item():
    # sem marcador não há item: a janela de oração continua sendo a única
    # fronteira, e a linha inteira NÃO é anexada
    text = ("We compared the venues carefully.\n"
            "The harbour hall costs two thousand euros for the evening.")
    assert repair_value("venue cost", "two thousand euros", text) == (
        "two thousand euros; "
        "the harbour hall costs two thousand euros for the evening.")


def test_item_body_already_in_the_value_is_not_appended_twice():
    text = "- Cedar Loop: a flat five kilometer walk"
    assert repair_value("recommended hike",
                        "cedar loop: a flat five kilometer walk", text) == (
        "cedar loop: a flat five kilometer walk")


def test_item_lookup_keys_on_the_head_of_a_composed_value():
    # o valor já composto ('; ') é localizado pelo NÚCLEO — o que o extrator
    # copiou da linha do item, não a composição inteira
    text = "- Cedar Loop: a flat five kilometer walk by the river"
    assert repair_value("hike option", "cedar loop; iron hill", text) == (
        "cedar loop; iron hill; "
        "cedar loop: a flat five kilometer walk by the river")


def test_value_absent_from_every_line_recovers_no_item():
    text = "- Cedar Loop: a flat five kilometer walk by the river"
    assert repair_value("recommended hike", "seventeen tandem bicycles",
                        text) == "seventeen tandem bicycles"


def test_repair_triples_uses_the_text_of_the_asserting_unit():
    units = [MemoryUnit(id="a", text="The flight lands at 7pm on Tuesday.", ts=1),
             MemoryUnit(id="b", text="The rent is 900 euros a month.", ts=2)]
    repaired = repair_triples(units, {"a": [("user", "flight arrival", "7pm")],
                                      "b": [("user", "rent", "900 euros")]})
    assert repaired == {
        "a": [("user", "flight arrival", "7pm; the flight lands at 7pm on tuesday.")],
        "b": [("user", "rent", "900 euros; the rent is 900 euros a month.")]}


def test_repair_triples_keeps_subject_relation_and_slot_keys_identical():
    units = [MemoryUnit(id="a", text="The reception is booked for the 12th of June.",
                        ts=1)]
    triples = {"a": [("user", "reception date", "the 12th of june"),
                     ("user", "venue booked at", "the old chapel")]}
    before = Scene.from_multi(units, triples)
    after = Scene.from_multi(units, repair_triples(units, triples))
    assert list(after.slots) == list(before.slots)
    assert [(slot.subject, slot.relation) for slot in after.slots.values()] == [
        (slot.subject, slot.relation) for slot in before.slots.values()]


def test_repair_triples_does_not_mutate_the_extracted_facts():
    units = [MemoryUnit(id="a", text="The rent is 900 euros a month.", ts=1)]
    triples = {"a": [("user", "rent", "900 euros")]}
    repair_triples(units, triples)
    assert triples == {"a": [("user", "rent", "900 euros")]}


def test_triple_of_an_unknown_unit_keeps_the_label_echo_without_a_window():
    repaired = repair_triples([], {"ghost": [("user", "meeting at the cafe", "3pm")]})
    assert repaired == {"ghost": [("user", "meeting at the cafe", "3pm; the cafe")]}
