<?php

namespace App\Controller;

use Doctrine\DBAL\Connection;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final class SegmentationController extends AbstractController
{
    #[Route('/admin/segmentation', name: 'app_admin_segmentation')]
    public function index(Request $request, Connection $connection): Response
    {
        $segment = (string) $request->query->get('segment', '');

        $whereSql = '';
        $params = [];
        if ($segment !== '') {
            $whereSql = 'WHERE s.segment = :segment';
            $params['segment'] = $segment;
        }

        $clients = $connection->fetchAllAssociative(
            "SELECT c.id, c.nom, c.prenom, c.gouvernorat, s.segment
             FROM segments_ml s
             INNER JOIN client c ON c.id = s.client_id
             $whereSql
             ORDER BY c.nom ASC
             LIMIT 200",
            $params
        );

        $repartition = $connection->fetchAllAssociative(
            'SELECT segment, COUNT(*) as nb FROM segments_ml GROUP BY segment ORDER BY nb DESC'
        );

        return $this->render('admin_dashboard/segmentation.html.twig', [
            'clients' => $clients,
            'segment' => $segment,
            'repartition' => $repartition,
        ]);
    }
}