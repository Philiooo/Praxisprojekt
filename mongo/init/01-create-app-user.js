// Läuft nur beim allerersten Start des Containers (wenn das Volume leer ist).
// Legt einen Benutzer an, der nur in der App-Datenbank lesen und schreiben darf.
const dbName = process.env.MONGO_APP_DB;
const user = process.env.MONGO_APP_USER;
const pwd = process.env.MONGO_APP_PASSWORD;

db.getSiblingDB(dbName).createUser({
  user: user,
  pwd: pwd,
  roles: [{ role: "readWrite", db: dbName }],
});

print(`App-Benutzer ${user} für ${dbName} angelegt`);