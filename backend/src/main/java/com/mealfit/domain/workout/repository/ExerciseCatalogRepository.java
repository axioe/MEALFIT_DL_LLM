package com.mealfit.domain.workout.repository;

import com.mealfit.domain.workout.entity.ExerciseCatalog;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

public interface ExerciseCatalogRepository extends JpaRepository<ExerciseCatalog, Long> {

    /** 활성 운동과 부담 부위를 한 번에 읽는다 (약 60행). */
    @Query("select distinct e from ExerciseCatalog e left join fetch e.loadAreas where e.active = true")
    List<ExerciseCatalog> findAllActiveWithLoadAreas();

    /** [운동근육] 활성 운동의 자극 근육 (code, muscle, role). V23 exercise_catalog_muscles. */
    @Query(value = """
        select e.code, m.muscle, m.role
        from exercise_catalog_muscles m join exercise_catalog e on e.id = m.exercise_id
        where e.active = true
        order by e.code, m.role, m.muscle
        """, nativeQuery = true)
    List<Object[]> findActiveMuscleRows();
}
