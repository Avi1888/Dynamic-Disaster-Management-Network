from controller.hybrid import HybridRoutingPolicy


def test_directional_hysteresis_is_independent():
    policy = HybridRoutingPolicy(.70, .10)
    assert policy.select_route(1, 2, 1, .86, True)[0] == "congestion"
    assert policy.select_route(2, 1, 1, .01, True)[0] == "dijkstra"
    assert policy.select_route(1, 2, 1, .65, True)[0] == "congestion"
    assert policy.select_route(1, 2, 1, .59, True)[0] == "dijkstra"


def test_stale_sample_preserves_route_state():
    policy = HybridRoutingPolicy(.70, .10)
    policy.select_route(1, 2, 1, .80, True)
    assert policy.select_route(1, 2, 1, None, False)[2] is True
    assert policy.select_route(2, 1, 1, .01, True)[0] == "dijkstra"
    assert policy.select_route(1, 2, 1, .65, True)[0] == "congestion"
