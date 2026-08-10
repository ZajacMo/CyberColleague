# Seeding

Database seeding system for populating initial/builtin data on app startup.

## Documentation

Seeds must be deterministic and safe to run against a newly created database.

## Quick Reference

To add a new seeder:
1. Create a class implementing `ISeeder` in this directory
2. Add it to the `seeders` array in `index.ts`
