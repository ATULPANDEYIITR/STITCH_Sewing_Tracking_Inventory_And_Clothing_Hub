from app.garments import create_garment, list_garments
from app.inventory.fabric_tracking import create_inventory_item
from stitch_sewing_tracking_inventory_and_clothing_hub import ProjectService


def test_original_app_modules_delegate_to_the_core_service():
    service = ProjectService()
    try:
        customer = service.create_customer("Compatibility check")
        garment = create_garment(service, customer["id"], "Kurta", "Kurta")
        inventory = create_inventory_item(service, "CMP-1", "Cotton", "metre", quantity=2)
        assert list_garments(service, customer_id=customer["id"])[0]["id"] == garment["id"]
        assert service.get_inventory_item(inventory["id"])["quantity"] == 2
    finally:
        service.close()
