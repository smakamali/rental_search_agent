"""Live smoke test: call rental_search adapter against REALTOR.CA via pyRealtor."""

from rental_search_agent.adapter import SearchBackendError, search
from rental_search_agent.models import RentalSearchFilters


def main() -> None:
    filters = RentalSearchFilters(
        min_bedrooms=1,
        location="Vancouver",
        listing_type="for_rent",
        rent_max=4000,
    )
    print("Running rental_search for Vancouver (for_rent, min 1 bed, max $4000/mo)...")
    try:
        result = search(filters)
    except SearchBackendError as e:
        print(f"SearchBackendError: {e}")
        raise SystemExit(1) from e
    except Exception as e:
        print(f"Error ({type(e).__name__}): {e}")
        raise SystemExit(1) from e

    print(f"total_count: {result.total_count}")
    if not result.listings:
        print("No listings returned.")
        raise SystemExit(1)

    print("Sample listings:")
    for i, listing in enumerate(result.listings[:5], 1):
        print(
            f"  {i}. {listing.address} | {listing.bedrooms} bed | "
            f"${listing.price:,.0f}/mo | {listing.url[:70]}"
        )
    print("OK: rental_search returned results.")


if __name__ == "__main__":
    main()
