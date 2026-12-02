package com.mealfit.integration;

import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import java.sql.*;
import static org.assertj.core.api.Assertions.*;

@EnabledIfEnvironmentVariable(named="PG_EXPIRY_UPGRADE_URL", matches="jdbc:postgresql://127\\.0\\.0\\.1:15439/expiry_upgrade")
class ExpiryMigrationUpgradeTest {
    // 별도 빈 DB에서 V18 기존 데이터가 V21 이후 보존되는지 검증함.
    @Test void preservesLegacyRowsWithoutInventingDates() throws Exception {
        String url=System.getenv("PG_EXPIRY_UPGRADE_URL");
        String user=System.getenv("PG_TEST_USERNAME"), password=System.getenv("PG_TEST_PASSWORD");
        Flyway.configure().dataSource(url,user,password).locations("classpath:db/migration/postgresql", "classpath:db/vendor/postgresql")
            .target("18").load().migrate();
        try(Connection connection=DriverManager.getConnection(url,user,password); Statement sql=connection.createStatement()) {
            sql.executeUpdate("insert into users(id,email,password_hash,created_at,updated_at) values(991901,'expiry-upgrade@example.invalid','TEST_ONLY',current_timestamp,current_timestamp)");
            sql.executeUpdate("""
                insert into inventory_lots(user_id,ingredient_name,quantity,unit,storage_location,min_stock_qty,status,expiry_date,memo,created_at,updated_at)
                values(991901,'우유',2.5,'L','FRIDGE',0,'ACTIVE','2026-12-10','legacy-test-only',current_timestamp,current_timestamp),
                      (991901,'감자',3,'개','PANTRY',0,'ACTIVE',null,null,current_timestamp,current_timestamp)
                """);
        }
        Flyway.configure().dataSource(url,user,password).locations("classpath:db/migration/postgresql", "classpath:db/vendor/postgresql").load().migrate();
        try(Connection connection=DriverManager.getConnection(url,user,password); Statement sql=connection.createStatement();
            ResultSet result=sql.executeQuery("select * from inventory_lots where user_id=991901 order by ingredient_name desc")) {
            int count=0;
            while(result.next()) {
                count++;
                assertThat(result.getDate("stocked_on")).isNull();
                assertThat(result.getObject("is_opened")).isNull();
                assertThat(result.getString("stock_in_source")).isEqualTo("UNKNOWN");
                assertThat(result.getDate("predicted_expiry_date")).isNull();
                if(result.getDate("expiry_date")!=null) {
                    assertThat(result.getString("expiry_source")).isEqualTo("USER");
                    assertThat(result.getBigDecimal("quantity")).isEqualByComparingTo("2.5");
                    assertThat(result.getString("memo")).isEqualTo("legacy-test-only");
                } else assertThat(result.getString("expiry_source")).isNull();
            }
            assertThat(count).isEqualTo(2);
        }
    }
}
