from langchain_core.messages import HumanMessage

from okta.tdi.external.backend.graph.graph import Nodes, build_graph
from okta.tdi.external.common.agent.state import ChatAgentState, ChatInputState, ChatOutputState


def test_one_to_one_transition():
    t = Nodes.START.to(Nodes.END)
    assert t.is_edge()
    assert t.source == Nodes.START.value
    assert t.target == Nodes.END.value


def test_one_to_many_transition():
    t = Nodes.START.to_many(
        Nodes.SETUP, Nodes.END,
        policy=lambda state: Nodes.SETUP.value if state.input_message.content == "setup" else Nodes.END.value
    )
    assert not t.is_edge()
    assert t.source == Nodes.START.value
    assert isinstance(t.target, list)
    assert len(t.target) == 2
    assert t(ChatAgentState(input_message=HumanMessage("end"))) == Nodes.END.value.name
    assert t(ChatAgentState(input_message=HumanMessage("setup"))) == Nodes.SETUP.value.name


def test_build_graph():
    g = build_graph(ChatAgentState, ChatInputState, ChatOutputState, [
        Nodes.START.to(Nodes.SETUP), Nodes.SETUP.to(Nodes.END)
    ])
    assert Nodes.SETUP.value.name in g.nodes
    assert (Nodes.START.value.name, Nodes.SETUP.value.name) in g.edges
    assert (Nodes.SETUP.value.name, Nodes.END.value.name) in g.edges
