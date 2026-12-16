"""Deliver and replay a structured water-quality observation in memory."""
import asyncio

from a2a_events import A2AEventsPublisher, InMemorySubscriber, InMemoryTransport, PublisherConfig, Topic

PUBLISHER = "https://station.example/card"
SUBSCRIBER = "https://operations.example/card"
TOPIC = "water.station.observed"
EVENT_TYPE = "water.station.icsp.v0.8"

# Synthetic fixture produced by ICSP's encoder and validated with the demo policy.
PAYLOAD = {'icsp': '0.8',
 'registry': 'usgs_estuary@4',
 'reg_hash': '8997a3d8436a0db8',
 'as_of': '2026-12-08T09:00:00Z',
 'decision': {'p_event': 0.42,
              'p_basis': 'calibrated',
              'base_rate': 0.0381,
              'model': 'demo_scenario@1',
              'action_band': 2,
              'policy': 'usgs_estuary_actions@2',
              'policy_hash': '86000e0c6a948789',
              'n_danger': 1,
              'n_obs': 5,
              'nets_danger': {'water': 1},
              'worst_net': 'water'},
 'nets': [{'id': 'water',
           'code': '10000',
           'trigrams': [1, None],
           'body': {'do': [4.5, 1.5, 0.99, 1],
                    'temp': [22.0, -8.0, 0.0, 0],
                    'cond': [18000.0, -17000.0, 0.0, 0],
                    'ph': [8.2, -0.4, 0.0, 0],
                    'turb': [12.0, -38.0, 0.01, 0]}}]}


async def main() -> None:
    transport = InMemoryTransport()
    receiver = InMemorySubscriber(SUBSCRIBER, transport)
    publisher = A2AEventsPublisher(
        PUBLISHER, transport, config=PublisherConfig(card_resolver=lambda _url: receiver.card())
    )
    publisher.declare_topic(Topic(name=TOPIC))
    subscription = await publisher.subscribe(SUBSCRIBER, TOPIC, lease_seconds=3600)
    await publisher.publish(TOPIC, EVENT_TYPE, PAYLOAD)
    assert len(receiver.received) == 1
    replay = await publisher.replay(subscription.subscription_id, from_cursor="earliest")
    assert len(replay["events"]) == 1
    assert replay["events"][0]["data"] == PAYLOAD
    print("Delivered once and retained the full ICSP observation for replay.")


if __name__ == "__main__":
    asyncio.run(main())
