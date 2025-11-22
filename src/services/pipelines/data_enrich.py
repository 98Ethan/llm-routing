from datetime import datetime

# assuming these are defined somewhere in your codebase
# from .caches import UserProfileCache, ModelMetadataCache
# from .geo import GeoLocationResolver


class DataEnrichmentProcessor:
    def __init__(self):
        self.user_cache = UserProfileCache()
        self.model_cache = ModelMetadataCache()
        self.geo_resolver = GeoLocationResolver()

    async def enrich_query_event(self, raw_event: dict) -> dict:
        enriched = raw_event.copy()

        # User profile enrichment
        user_profile = await self.user_cache.get(raw_event['user_id'])
        enriched.update({
            'user_tier': user_profile.tier,
            'user_organization': user_profile.organization,
            'user_timezone': user_profile.timezone,
        })

        # Model metadata enrichment
        model_info = await self.model_cache.get(raw_event['selected_model'])
        enriched.update({
            'model_provider': model_info.provider,
            'model_cost_per_token': model_info.cost_per_token,
            'model_capabilities': model_info.capabilities,
        })

        # Geographic enrichment (if IP available)
        if 'client_ip' in raw_event:
            geo_info = await self.geo_resolver.resolve(raw_event['client_ip'])
            enriched.update({
                'client_country': geo_info.country,
                'client_region': geo_info.region,
            })

        # Derived metrics
        enriched.update({
            'cost_per_token': enriched['cost_cents'] / max(1, enriched.get('token_count', 1)),
            'hour_of_day': datetime.fromtimestamp(raw_event['timestamp']).hour,
            'day_of_week': datetime.fromtimestamp(raw_event['timestamp']).weekday(),
        })

        return enriched
